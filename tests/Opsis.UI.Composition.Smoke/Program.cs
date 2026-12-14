using Opsis.UI.Composition;

internal static class Program
{
    [STAThread]
    static int Main()
    {
        Application.SetHighDpiMode(HighDpiMode.PerMonitorV2);
        using var window = new CompositionWindow();
        using var renderer = new CompositionGlassRenderer(allowSoftware: true);
        Check(renderer.IsReady, $"device initialization HRESULT=0x{renderer.LastError:X8}");
        Console.WriteLine("Hardware accelerated: " + renderer.IsHardwareAccelerated);
        var style = new CompositionGlassStyle(Color.FromArgb(21, 52, 81), .7f, 20, .85f, .8f);
        using var backdrop = new Bitmap(320, 180);
        using (var g = Graphics.FromImage(backdrop))
        { g.Clear(Color.Navy); g.FillRectangle(Brushes.Orange, 60, 25, 120, 100); }
        for (int i = 0; i < 20; i++)
        {
            using var pane = renderer.Attach(window.Handle) ?? throw new Exception($"Attach HRESULT=0x{renderer.LastError:X8}");
            Check(renderer.PaneCount == 1, "one pane");
            Check(renderer.Attach(window.Handle) == null, "duplicate HWND refused");
            Check(pane.Render(new Size(320, 180), style), $"draw HRESULT=0x{renderer.LastError:X8}");
            Check(pane.SetBackdrop(backdrop), $"backdrop upload HRESULT=0x{renderer.LastError:X8}");
            Check(pane.Render(new Size(640, 360), style with { Gloss = .4f, Blur = 8, Refraction = .65f, Dispersion = .6f, Microtexture = .35f, Depth = .5f, InteractiveLight = .7f, LightX = .25f, LightY = .75f }), $"blur and displacement HRESULT=0x{renderer.LastError:X8}");
            Check(pane.SetBackdrop(null), "clear backdrop");
            Check(renderer.Diagnostics.BackdropPixels == 0, "backdrop clear immediately releases accounting");
            long rendered = renderer.Diagnostics.SuccessfulRenders;
            Check(!pane.Render(new Size(640, 360), style with { Opacity = float.NaN }), "NaN style refused");
            Check(!pane.Render(new Size(640, 360), style with { LightX = float.PositiveInfinity }), "nonfinite optics refused");
            Check(!pane.Render(new Size(640, 360), style with { Gloss = -1 }), "invalid normalized style refused");
            Check(renderer.Diagnostics.SuccessfulRenders == rendered, "invalid styles never reach native render");
            Check(pane.Render(new Size(640, 360), style), "valid style recovers after rejection");
            Check(!pane.Render(new Size(5000, 5000), style), "invalid size rejected");
            Check(pane.Render(new Size(640, 360), style), "valid redraw");
        }
        Check(renderer.PaneCount == 0, "all panes released");
        Check(renderer.Diagnostics.SuccessfulRenders >= 20, "actual draw counter");
        Check(renderer.Diagnostics.SurfacePixels == 0 && renderer.Diagnostics.BackdropPixels == 0, "surface accounting returns to zero");
        Console.WriteLine(System.Text.Json.JsonSerializer.Serialize(renderer.Diagnostics));
        // Exercise actual resolver fallback with explicit host snapshots, without
        // changing system accessibility settings or polling the desktop.
        var oldContrast=Opsis.UI.GlassEnvironment.HighContrastOverride;
        var oldTransparency=Opsis.UI.GlassEnvironment.TransparencyEnabledOverride;
        var oldLimits=Opsis.UI.GlassEnvironment.RuntimeLimitsProvider;
        var oldTier=Opsis.UI.GlassEnvironment.MachineTierOverride;
        try
        {
            Opsis.UI.GlassEnvironment.HighContrastOverride=()=>false;
            Opsis.UI.GlassEnvironment.TransparencyEnabledOverride=()=>true;
            Opsis.UI.GlassEnvironment.MachineTierOverride=()=>Opsis.UI.GlassTier.High;
            Opsis.UI.GlassEnvironment.RuntimeLimitsProvider=()=>new();
            var settings=Opsis.UI.GlassSettings.CreateSignature();
            Check(Opsis.UI.GlassState.Resolve(settings).Active,"signature active with supported environment");
            settings.ReducedEffects=true;
            Check(Opsis.UI.GlassState.Resolve(settings).Reason==Opsis.UI.GlassOffReason.ReducedEffects,"reduced effects fallback");
            settings.ReducedEffects=false;
            Opsis.UI.GlassEnvironment.HighContrastOverride=()=>true;
            Check(Opsis.UI.GlassState.Resolve(settings).Reason==Opsis.UI.GlassOffReason.HighContrast,"high contrast fallback");
            Opsis.UI.GlassEnvironment.HighContrastOverride=()=>false;
            Opsis.UI.GlassEnvironment.RuntimeLimitsProvider=()=>new(SafeMode:true);
            Check(!Opsis.UI.GlassState.Resolve(settings).Active,"safe mode fallback");
            Opsis.UI.GlassEnvironment.RuntimeLimitsProvider=()=>new(BatterySaver:true);
            Check(Opsis.UI.GlassState.Resolve(settings).Tier==Opsis.UI.GlassTier.Low,"battery saver cap");
        }
        finally
        {
            Opsis.UI.GlassEnvironment.HighContrastOverride=oldContrast;
            Opsis.UI.GlassEnvironment.TransparencyEnabledOverride=oldTransparency;
            Opsis.UI.GlassEnvironment.RuntimeLimitsProvider=oldLimits;
            Opsis.UI.GlassEnvironment.MachineTierOverride=oldTier;
        }
        // Hidden-form fallback is deterministic: release invalidates the first
        // queued callback, and the next geometry change owns the new callback.
        using (var form = new Form())
        {
            int snapshots = 0;
            using var binding = new CompositionPaneBinding(form, renderer,
                () => { snapshots++; return Opsis.UI.GlassState.Resolve(Opsis.UI.GlassSettings.CreateSignature()); },
                _ => style, () => false);
            _ = form.Handle; // queues initial sync
            Check(!binding.Sync(), "hidden form falls back");
            int before = snapshots;
            form.Location = new Point(41, 52); // queue a fresh sync after release
            Application.DoEvents();
            Check(snapshots == before + 1, "same-HWND release discards stale callback without losing fresh sync");
            Check(!binding.Active && renderer.PaneCount == 0, "inactive binding owns no pane");
        }
        Check(renderer.TryRecover(), "healthy recovery is a no-op");
        CheckLostAndReleasedFallback(style);
        renderer.Dispose();
        Check(!renderer.TryRecover(), "disposed device cannot resurrect");
        Console.WriteLine("PASS native composition lifecycle; no visual/readback or hardware performance certification.");
        return 0;
    }
    // Two bound forms: after device loss or renderer disposal neither may keep reporting Active
    // (the host would keep a transparent foreground over a pane that no longer exists).
    static void CheckLostAndReleasedFallback(CompositionGlassStyle style)
    {
        using var renderer = new CompositionGlassRenderer(allowSoftware: true);
        var oldContrast = Opsis.UI.GlassEnvironment.HighContrastOverride;
        Opsis.UI.GlassEnvironment.HighContrastOverride = () => false;
        try
        {
            var state = Opsis.UI.GlassState.Resolve(Opsis.UI.GlassSettings.CreateSignature()) with { Active = true, Tier = Opsis.UI.GlassTier.High };
            using var first = new Form { Size = new Size(320, 180), ShowInTaskbar = false };
            using var second = new Form { Size = new Size(320, 180), ShowInTaskbar = false };
            using var one = new CompositionPaneBinding(first, renderer, () => state, _ => style, () => true);
            using var two = new CompositionPaneBinding(second, renderer, () => state, _ => style, () => true);
            first.Show(); second.Show(); Application.DoEvents();
            Check(one.Sync() && two.Sync(), $"both bindings active HRESULT=0x{renderer.LastError:X8}");
            var restored = 0;
            one.ActiveChanged += active => { if (!active) restored++; };
            two.ActiveChanged += active => { if (!active) restored++; };
            var result = typeof(CompositionGlassRenderer).GetMethod("Result", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Instance)
                ?? throw new Exception("Result method missing");
            result.Invoke(renderer, new object[] { unchecked((int)0x887A0005) }); // DXGI_ERROR_DEVICE_REMOVED
            Application.DoEvents(); // posted syncs: release, restore foreground, then reattach on a new device
            Check(restored == 2, $"device loss restored both foregrounds, got {restored}");
            Check(renderer.IsReady && one.Active && two.Active && renderer.PaneCount == 2, "both bindings reattached after recovery");
            renderer.Dispose();
            Check(!one.Active && !two.Active && restored == 4 && renderer.PaneCount == 0, "renderer disposal restores foregrounds first");
            Check(!one.Sync() && !two.Sync(), "no resurrection after dispose");
        }
        finally { Opsis.UI.GlassEnvironment.HighContrastOverride = oldContrast; }
    }

    static void Check(bool condition, string label)
    { if (!condition) throw new InvalidOperationException(label); }
    sealed class CompositionWindow : NativeWindow, IDisposable
    {
        public CompositionWindow() => CreateHandle(new CreateParams
        {
            Caption = "OpsisCompositionSmoke", Style = unchecked((int)0x80000000),
            ExStyle = 0x00200000 | 0x08000000 | 0x00000080, Width = 640, Height = 360
        });
        public void Dispose() => DestroyHandle();
    }
}
