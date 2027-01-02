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
            Check(pane.Render(new Size(640, 360), style), "identical valid redraw");
            long cachedCount = renderer.Diagnostics.SuccessfulRenders;
            Check(!pane.Render(new Size(640, 360), style with { Opacity = float.NaN }), "failed attempt invalidates cache");
            Check(pane.Render(new Size(640, 360), style), "retry after failed attempt");
            Check(renderer.Diagnostics.SuccessfulRenders == cachedCount + 1, "retry performed a native draw");
        }
        using (var expiredWindow = new CompositionWindow())
        {
            using var pane = renderer.Attach(expiredWindow.Handle) ?? throw new Exception("attach expiring HWND");
            Check(pane.Render(new Size(320, 180), style), "initial draw on expiring HWND");
            expiredWindow.Dispose();
            Check(!pane.Render(new Size(320, 180), style), "destroyed HWND cannot report cached render success");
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
            Check(snapshots == before, "hidden queued sync skips state callback after same-HWND release");
            Check(!binding.Active && renderer.PaneCount == 0, "inactive binding owns no pane");
        }
        // A stale active snapshot must never admit a new backdrop after live policy changes.
        try
        {
            Opsis.UI.GlassEnvironment.HighContrastOverride = () => false;
            Opsis.UI.GlassEnvironment.TransparencyEnabledOverride = () => true;
            Opsis.UI.GlassEnvironment.MachineTierOverride = () => Opsis.UI.GlassTier.High;
            Opsis.UI.GlassEnvironment.RuntimeLimitsProvider = () => new();
            var cached = Opsis.UI.GlassState.Resolve(Opsis.UI.GlassSettings.CreateSignature());
            using var form = new Form { ShowInTaskbar = false, StartPosition = FormStartPosition.Manual, Location = new Point(40, 40), Size = new Size(200, 120) };
            using var binding = new CompositionPaneBinding(form, renderer, () => cached, _ => style, () => true);
            form.Show();
            Check(binding.Sync(), "visible fixture admits supported glass");
            using var frame = new Bitmap(64, 64);
            Check(binding.SubmitBackdrop(frame), "visible fixture admits backdrop");
            Opsis.UI.GlassEnvironment.HighContrastOverride = () => true;
            Check(!binding.SubmitBackdrop(frame), "live high contrast rejects stale active snapshot");
            Check(!binding.Active && renderer.PaneCount == 0 && renderer.Diagnostics.BackdropPixels == 0,
                "high contrast releases pane and backdrop accounting");
            Opsis.UI.GlassEnvironment.HighContrastOverride = () => false;
            Check(binding.Sync(), "visible fixture restores after high contrast");
            Opsis.UI.GlassEnvironment.TransparencyEnabledOverride = () => false;
            Check(!binding.SubmitBackdrop(frame) && !binding.Active && renderer.PaneCount == 0,
                "live transparency opt-out rejects stale active snapshot");
        }
        finally
        {
            Opsis.UI.GlassEnvironment.HighContrastOverride = oldContrast;
            Opsis.UI.GlassEnvironment.TransparencyEnabledOverride = oldTransparency;
            Opsis.UI.GlassEnvironment.RuntimeLimitsProvider = oldLimits;
            Opsis.UI.GlassEnvironment.MachineTierOverride = oldTier;
        }
        Check(renderer.TryRecover(), "healthy recovery is a no-op");
        CheckLostAndReleasedFallback(style);
        CheckReentrantBindingCallbacks(style);
        CheckHiddenHostSkipsCallbacks(style);
        CheckDisposalDuringCallbacks(style);
        CheckWindowTransitions(style);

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
        var oldTransparency = Opsis.UI.GlassEnvironment.TransparencyEnabledOverride;
        var oldTier = Opsis.UI.GlassEnvironment.MachineTierOverride;
        var oldLimits = Opsis.UI.GlassEnvironment.RuntimeLimitsProvider;
        Opsis.UI.GlassEnvironment.HighContrastOverride = () => false;
        Opsis.UI.GlassEnvironment.TransparencyEnabledOverride = () => true;
        Opsis.UI.GlassEnvironment.MachineTierOverride = () => Opsis.UI.GlassTier.High;
        Opsis.UI.GlassEnvironment.RuntimeLimitsProvider = () => new();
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
            var sample = typeof(CompositionGlassRenderer).GetMethod("RecordMemorySample",
                System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Instance)
                ?? throw new Exception("RecordMemorySample method missing");
            sample.Invoke(renderer, new object[] { 0, 90UL, 100UL });
            Check(renderer.Diagnostics.LocalVideoMemoryUsage == 90 && renderer.Diagnostics.LocalVideoMemoryBudget == 100,
                "successful DXGI sample is reflected in diagnostics");
            sample.Invoke(renderer, new object[] { unchecked((int)0x80004005), 90UL, 100UL });
            Check(renderer.Diagnostics.LocalVideoMemoryUsage == 0 && renderer.Diagnostics.LocalVideoMemoryBudget == 0,
                "failed DXGI sample invalidates old memory pressure");
            sample.Invoke(renderer, new object[] { 0, 90UL, 100UL });
            long drawsBeforeLoss = renderer.Diagnostics.SuccessfulRenders;
            var tierBeforeLoss = renderer.AdaptiveTier;
            result.Invoke(renderer, new object[] { unchecked((int)0x887A0005) }); // DXGI_ERROR_DEVICE_REMOVED
            Check(renderer.Diagnostics.LocalVideoMemoryUsage == 0 && renderer.Diagnostics.LocalVideoMemoryBudget == 0 &&
                renderer.Diagnostics.SubmissionMilliseconds == 0, "device loss invalidates per-device measurements immediately");
            Check(renderer.Diagnostics.SuccessfulRenders == drawsBeforeLoss && renderer.AdaptiveTier == tierBeforeLoss,
                "device loss preserves lifetime draw count and conservative adaptive tier");
            Application.DoEvents(); // posted syncs: release, restore foreground, then reattach on a new device
            Check(restored == 2, $"device loss restored both foregrounds, got {restored}");
            Check(renderer.IsReady && one.Active && two.Active && renderer.PaneCount == 2, "both bindings reattached after recovery");
            one.ActiveChanged += active => { if (!active) throw new InvalidOperationException("test subscriber failure"); };
            int laterRestores = 0;
            one.ActiveChanged += active => { if (!active) laterRestores++; };
            sample.Invoke(renderer, new object[] { 0, 90UL, 100UL });
            bool failureReported = false;
            try { renderer.Dispose(); }
            catch (AggregateException ex)
            {
                failureReported = ex.InnerExceptions.Any(e => e is InvalidOperationException && e.Message == "test subscriber failure");
            }
            Check(failureReported, "subscriber failure is reported after notification fanout");
            Check(!one.Active && !two.Active && restored == 4 && renderer.PaneCount == 0, "renderer disposal restores all foregrounds even if one subscriber fails");
            Check(laterRestores == 1, "same binding notifies later foreground owners despite earlier failure");
            Check(renderer.Diagnostics.LocalVideoMemoryUsage == 0 && renderer.Diagnostics.LocalVideoMemoryBudget == 0 &&
                renderer.Diagnostics.SubmissionMilliseconds == 0, "disposal invalidates device telemetry despite callback failure");
            Check(!one.Sync() && !two.Sync(), "no resurrection after dispose");
        }
        finally
        {
            Opsis.UI.GlassEnvironment.HighContrastOverride = oldContrast;
            Opsis.UI.GlassEnvironment.TransparencyEnabledOverride = oldTransparency;
            Opsis.UI.GlassEnvironment.MachineTierOverride = oldTier;
            Opsis.UI.GlassEnvironment.RuntimeLimitsProvider = oldLimits;
        }
    }


    static void CheckHiddenHostSkipsCallbacks(CompositionGlassStyle style)
    {
        var oldContrast = Opsis.UI.GlassEnvironment.HighContrastOverride;
        var oldTransparency = Opsis.UI.GlassEnvironment.TransparencyEnabledOverride;
        var oldTier = Opsis.UI.GlassEnvironment.MachineTierOverride;
        var oldLimits = Opsis.UI.GlassEnvironment.RuntimeLimitsProvider;
        try
        {
            Opsis.UI.GlassEnvironment.HighContrastOverride = () => false;
            Opsis.UI.GlassEnvironment.TransparencyEnabledOverride = () => true;
            Opsis.UI.GlassEnvironment.MachineTierOverride = () => Opsis.UI.GlassTier.High;
            Opsis.UI.GlassEnvironment.RuntimeLimitsProvider = () => new();
            var state = Opsis.UI.GlassState.Resolve(Opsis.UI.GlassSettings.CreateSignature());
            using var renderer = new CompositionGlassRenderer(allowSoftware: true);
            using var form = new Form { Size = new Size(200, 120), ShowInTaskbar = false };
            int reads = 0, styles = 0;
            using var binding = new CompositionPaneBinding(form, renderer,
                () => { reads++; return state; }, _ => { styles++; return style; }, () => true);
            Check(!binding.Sync() && reads == 0 && styles == 0 && !form.IsHandleCreated,
                "hidden initial host is not created by state/style callbacks");
            form.Show();
            Check(binding.Sync() && binding.Active && reads > 0 && styles > 0, "visible host renders");
            form.Hide();
            int stateReads = reads, styleReads = styles;
            Check(!binding.Sync() && !binding.Active && renderer.PaneCount == 0,
                "explicit hidden sync restores fallback");
            Application.DoEvents();
            Check(reads == stateReads && styles == styleReads, "hidden queued sync skips host callbacks");
            form.Show();
            Check(binding.Sync() && binding.Active && renderer.PaneCount == 1, "host resumes with one pane");
            // The caller may still hold the high-tier state after a power change.
            Opsis.UI.GlassEnvironment.RuntimeLimitsProvider = () => new(GpuUnavailable: true);
            Check(!binding.Sync() && !binding.Active && renderer.PaneCount == 0,
                "cached high-tier style cannot bypass live GPU ceiling");
            Opsis.UI.GlassEnvironment.RuntimeLimitsProvider = () => new();
            Check(binding.Sync() && binding.Active && renderer.PaneCount == 1, "valid tier restores one pane");
            Opsis.UI.GlassEnvironment.RuntimeLimitsProvider = () => new(Locked: true);
            Check(!binding.SubmitBackdrop(null) && !binding.Active && renderer.PaneCount == 0,
                "locked session clears the pane before backdrop upload");
            Opsis.UI.GlassEnvironment.RuntimeLimitsProvider = () => new();
            Check(binding.Sync() && binding.Active && renderer.PaneCount == 1, "unlock restores one pane");
        }
        finally
        {
            Opsis.UI.GlassEnvironment.HighContrastOverride = oldContrast;
            Opsis.UI.GlassEnvironment.TransparencyEnabledOverride = oldTransparency;
            Opsis.UI.GlassEnvironment.MachineTierOverride = oldTier;
            Opsis.UI.GlassEnvironment.RuntimeLimitsProvider = oldLimits;
        }
    }

    static void CheckReentrantBindingCallbacks(CompositionGlassStyle style)
    {
        using var renderer = new CompositionGlassRenderer(allowSoftware: true);
        var oldContrast = Opsis.UI.GlassEnvironment.HighContrastOverride;
        var oldTransparency = Opsis.UI.GlassEnvironment.TransparencyEnabledOverride;
        var oldTier = Opsis.UI.GlassEnvironment.MachineTierOverride;
        var oldLimits = Opsis.UI.GlassEnvironment.RuntimeLimitsProvider;
        try
        {
            Opsis.UI.GlassEnvironment.HighContrastOverride = () => false;
            Opsis.UI.GlassEnvironment.TransparencyEnabledOverride = () => true;
            Opsis.UI.GlassEnvironment.MachineTierOverride = () => Opsis.UI.GlassTier.High;
            Opsis.UI.GlassEnvironment.RuntimeLimitsProvider = () => new();
            var state = Opsis.UI.GlassState.Resolve(Opsis.UI.GlassSettings.CreateSignature());
            using var form = new Form { Size = new Size(200, 120), ShowInTaskbar = false };
            bool enabled = true;
            using var binding = new CompositionPaneBinding(form, renderer, () => state, _ => style, () => enabled);
            form.Show();
            Check(binding.Sync(), "initial binding active");
            Action<bool> reenter = active =>
            {
                if (active) return;
                enabled = true;
                Check(!binding.Sync(), "release callback cannot reenter sync");
            };
            binding.ActiveChanged += reenter;
            enabled = false;
            Check(!binding.Sync() && !binding.Active && renderer.PaneCount == 0, "release remains complete");
            binding.ActiveChanged -= reenter;
            var policyTransitions = new List<bool>();
            Action<bool> disableOnActivation = active =>
            {
                policyTransitions.Add(active);
                if (active)
                {
                    enabled = false;
                    Check(!binding.Sync(), "activation callback cannot reenter sync");
                }
            };
            binding.ActiveChanged += disableOnActivation;
            Check(!binding.Sync() && !binding.Active && renderer.PaneCount == 0,
                "activation callback opt-out restores fallback before returning");
            Check(policyTransitions.SequenceEqual(new[] { true, false }),
                "opt-out publishes one activation and one fallback");
            binding.ActiveChanged -= disableOnActivation;
            enabled = true;
            Action<bool> hideOnActivation = active => { if (active) form.Hide(); };
            binding.ActiveChanged += hideOnActivation;
            Check(!binding.Sync() && !binding.Active && renderer.PaneCount == 0,
                "activation callback hide releases native pane before returning");
            binding.ActiveChanged -= hideOnActivation;
            form.Show();
            Action<bool> throwing = active =>
            {
                if (active) throw new InvalidOperationException("activation callback failure");
            };
            binding.ActiveChanged += throwing;
            bool failed = false;
            try { binding.Sync(); }
            catch (InvalidOperationException ex) when (ex.Message == "activation callback failure") { failed = true; }
            Check(failed && !binding.Active && renderer.PaneCount == 0, "activation failure restores fallback");
            binding.ActiveChanged -= throwing;
            binding.ActiveChanged += active => { if (active) binding.Dispose(); };
            var laterNotifications = new List<bool>();
            binding.ActiveChanged += active => laterNotifications.Add(active);
            Check(!binding.Sync() && !binding.Active && renderer.PaneCount == 0, "activation callback disposal cannot report success");
            Check(laterNotifications.SequenceEqual(new[] { false }),
                "nested disposal never delivers stale true after the foreground fallback");
        }
        finally
        {
            Opsis.UI.GlassEnvironment.HighContrastOverride = oldContrast;
            Opsis.UI.GlassEnvironment.TransparencyEnabledOverride = oldTransparency;
            Opsis.UI.GlassEnvironment.MachineTierOverride = oldTier;
            Opsis.UI.GlassEnvironment.RuntimeLimitsProvider = oldLimits;
        }
    }


    static void CheckDisposalDuringCallbacks(CompositionGlassStyle style)
    {
        var oldContrast = Opsis.UI.GlassEnvironment.HighContrastOverride;
        var oldTransparency = Opsis.UI.GlassEnvironment.TransparencyEnabledOverride;
        var oldTier = Opsis.UI.GlassEnvironment.MachineTierOverride;
        var oldLimits = Opsis.UI.GlassEnvironment.RuntimeLimitsProvider;
        try
        {
            Opsis.UI.GlassEnvironment.HighContrastOverride = () => false;
            Opsis.UI.GlassEnvironment.TransparencyEnabledOverride = () => true;
            Opsis.UI.GlassEnvironment.MachineTierOverride = () => Opsis.UI.GlassTier.High;
            Opsis.UI.GlassEnvironment.RuntimeLimitsProvider = () => new();
            var state = Opsis.UI.GlassState.Resolve(Opsis.UI.GlassSettings.CreateSignature());
            using (var renderer = new CompositionGlassRenderer(allowSoftware: true))
            using (var form = new Form { Size = new Size(200, 120), ShowInTaskbar = false })
            {
                bool disposeDuringState = false;
                CompositionPaneBinding? binding = null;
                using var owner = new CompositionPaneBinding(form, renderer,
                    () => { if (disposeDuringState) binding!.Dispose(); return state; },
                    _ => style, () => true);
                binding = owner;
                form.Show();
                Check(owner.Sync(), "initial backdrop fixture active");
                disposeDuringState = true;
                using var image = new Bitmap(64, 64);
                Check(!owner.SubmitBackdrop(image), "state callback can dispose before upload");
                Check(!owner.Active && renderer.PaneCount == 0, "disposed backdrop fixture owns no pane");
            }
            using (var renderer = new CompositionGlassRenderer(allowSoftware: true))
            using (var form = new Form { Size = new Size(200, 120), ShowInTaskbar = false })
            using (var binding = new CompositionPaneBinding(form, renderer, () => state, _ => style, () => true))
            {
                form.Show();
                Check(binding.Sync(), "initial recovery fixture active");
                binding.ActiveChanged += active => { if (!active) renderer.Dispose(); };
                var result = typeof(CompositionGlassRenderer).GetMethod("Result",
                    System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Instance)
                    ?? throw new Exception("Result method missing");
                result.Invoke(renderer, new object[] { unchecked((int)0x887A0005) });
                Check(!renderer.TryRecover(), "disposing during recovery prevents resurrection");
                Check(!renderer.IsReady && !binding.Active && renderer.PaneCount == 0,
                    "recovery callback releases every owned resource");
                Application.DoEvents();
                Check(!renderer.IsReady && !binding.Active, "queued callbacks cannot resurrect disposed renderer");
            }
        }
        finally
        {
            Opsis.UI.GlassEnvironment.HighContrastOverride = oldContrast;
            Opsis.UI.GlassEnvironment.TransparencyEnabledOverride = oldTransparency;
            Opsis.UI.GlassEnvironment.MachineTierOverride = oldTier;
            Opsis.UI.GlassEnvironment.RuntimeLimitsProvider = oldLimits;
        }
    }


    static void CheckWindowTransitions(CompositionGlassStyle style)
    {
        var oldContrast = Opsis.UI.GlassEnvironment.HighContrastOverride;
        var oldTransparency = Opsis.UI.GlassEnvironment.TransparencyEnabledOverride;
        var oldTier = Opsis.UI.GlassEnvironment.MachineTierOverride;
        var oldLimits = Opsis.UI.GlassEnvironment.RuntimeLimitsProvider;
        try
        {
            Opsis.UI.GlassEnvironment.HighContrastOverride = () => false;
            Opsis.UI.GlassEnvironment.TransparencyEnabledOverride = () => true;
            Opsis.UI.GlassEnvironment.MachineTierOverride = () => Opsis.UI.GlassTier.High;
            Opsis.UI.GlassEnvironment.RuntimeLimitsProvider = () => new();
            var state = Opsis.UI.GlassState.Resolve(Opsis.UI.GlassSettings.CreateSignature());
            using var renderer = new CompositionGlassRenderer(allowSoftware: true);
            using var form = new Form { Size = new Size(240, 160), ShowInTaskbar = false };
            using var binding = new CompositionPaneBinding(form, renderer, () => state, _ => style, () => true);
            // A foreground activation callback can resize the host and pump
            // messages before the outer Sync has left its reentrancy guard.
            int activationCount = 0;
            Action<bool> resizeDuringActivation = active =>
            {
                if (!active) return;
                activationCount++;
                form.Size = new Size(320, 210);
                Application.DoEvents();
            };
            binding.ActiveChanged += resizeDuringActivation;
            form.Show();
            Check(binding.Sync(), "window transition fixture active");
            Application.DoEvents();
            Check(activationCount == 1, "deferred geometry sync does not reactivate the foreground");
            binding.ActiveChanged -= resizeDuringActivation;
            void CheckGeometry(string label)
            {
                Check(binding.Active && renderer.PaneCount == 1, label + ": one active pane");
                Check(renderer.Diagnostics.SurfacePixels == (long)form.Bounds.Width * form.Bounds.Height,
                    label + ": native surface matches actual window bounds");
            }
            CheckGeometry("resize during activation and nested message pump");
            form.Size = new Size(360, 240);
            Application.DoEvents();
            CheckGeometry("resize");
            form.Hide();
            Application.DoEvents();
            Check(!binding.Active && renderer.PaneCount == 0 && renderer.Diagnostics.SurfacePixels == 0,
                "hide releases surface and restores foreground");
            form.Show();
            Application.DoEvents();
            CheckGeometry("show");
            form.WindowState = FormWindowState.Minimized;
            Application.DoEvents();
            Check(form.WindowState == FormWindowState.Minimized, "fixture entered minimized state");
            Check(!binding.Active && renderer.PaneCount == 0 && renderer.Diagnostics.SurfacePixels == 0,
                "minimize releases surface and restores foreground");
            form.WindowState = FormWindowState.Normal;
            Application.DoEvents();
            CheckGeometry("restore");
        }
        finally
        {
            Opsis.UI.GlassEnvironment.HighContrastOverride = oldContrast;
            Opsis.UI.GlassEnvironment.TransparencyEnabledOverride = oldTransparency;
            Opsis.UI.GlassEnvironment.MachineTierOverride = oldTier;
            Opsis.UI.GlassEnvironment.RuntimeLimitsProvider = oldLimits;
        }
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
        public void Dispose() { if (Handle != IntPtr.Zero) DestroyHandle(); }
    }
}
