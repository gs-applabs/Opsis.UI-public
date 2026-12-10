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
        Check(renderer.TryRecover(), "healthy recovery is a no-op");
        renderer.Dispose();
        Check(!renderer.TryRecover(), "disposed device cannot resurrect");
        Console.WriteLine("PASS native composition lifecycle; no visual/readback or hardware performance certification.");
        return 0;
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
