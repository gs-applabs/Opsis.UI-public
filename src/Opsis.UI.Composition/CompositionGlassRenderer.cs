using System.Runtime.InteropServices;
using System.Drawing.Imaging;
using System.Drawing.Drawing2D;

namespace Opsis.UI.Composition;

/// <summary>Style for a premultiplied-alpha GPU surface. No desktop pixels are captured.
/// Radius is in device pixels; the other values are normalized to 0..1.</summary>
public sealed record CompositionGlassStyle(Color Tint, float Opacity, float Radius, float Gloss, float Rim)
{
    public float Blur { get; init; }
    public float Refraction { get; init; }
    public float Dispersion { get; init; }
    public float Microtexture { get; init; }
    public float Depth { get; init; }
    public float InteractiveLight { get; init; }
    public float LightX { get; init; } = .5f;
    public float LightY { get; init; } = .5f;
    public static CompositionGlassStyle FromState(GlassState state, Color tint, float dpiScale = 1) =>
        new(tint, (float)(.10 + .30 * state.Intensity), state.CornerRadius * dpiScale, (float)state.Gloss, (float)state.Rim)
        { Blur = state.BlurPx, Refraction = state.Tier == GlassTier.High ? (float)state.Gloss : 0 };
}

/// <summary>One Direct3D/Direct2D/DirectComposition device per host UI thread.
/// The target HWND must be owned by this process and reserved for composition, not a GDI text/control window.
/// The host must destroy panes before destroying their HWNDs and dispose on the creating UI thread.</summary>
public sealed class CompositionGlassRenderer : IDisposable
{
    private readonly int thread = Environment.CurrentManagedThreadId;
    private readonly HashSet<CompositionGlassPane> panes = new();
    private IntPtr device;
    private readonly bool allowSoftware;
    private bool disposed;
    private bool deviceLost, releasingDevice;
    private long retryAfter;
    private long nextMemorySample;
    private int slowFrames, fastFrames;
    private double submissionMs;
    private bool hasSubmissionSample;
    private ulong memoryUsage, memoryBudget;
    private GlassTier adaptiveTier = GlassTier.High;
    private long renders, rejected;
    public GlassTier AdaptiveTier => adaptiveTier;
    public CompositionDiagnostics Diagnostics => new(IsReady, IsHardwareAccelerated, panes.Count,
        panes.Sum(p => p.PixelCount), panes.Sum(p => p.BackdropPixelCount), renders, rejected,
        submissionMs, memoryUsage, memoryBudget, adaptiveTier, LastError);

    // Use actual DXGI process-local video-memory accounting and measured CPU submission
    // cost, not a fabricated GPU utilization percentage. Hysteresis avoids oscillation.
    private void Observe(double elapsed)
    {
        submissionMs = hasSubmissionSample ? submissionMs*.9 + elapsed*.1 : elapsed;
        hasSubmissionSample = true;
        var now = Environment.TickCount64;
        if (now >= nextMemorySample)
        {
            nextMemorySample = now + 2000;
            int hr = Native.QueryMemory(device, out var used, out var budget);
            RecordMemorySample(hr, used, budget);
        }
        bool pressure = memoryBudget > 0 && memoryUsage / (double)memoryBudget > .85;
        if (pressure || submissionMs > 18) { slowFrames++; fastFrames = 0; }
        else if (submissionMs < 7 && (memoryBudget == 0 || memoryUsage / (double)memoryBudget < .65))
        { fastFrames++; slowFrames = 0; }
        else { slowFrames = fastFrames = 0; }
        if (slowFrames >= 6 && adaptiveTier > GlassTier.Low) { adaptiveTier--; slowFrames = 0; }
        if (fastFrames >= 90 && adaptiveTier < GlassTier.High) { adaptiveTier++; fastFrames = 0; }
    }
    // Failed or unavailable DXGI samples must not keep an old memory budget
    // alive in the quality governor or masquerade as current diagnostics.
    private void RecordMemorySample(int hr, ulong usage, ulong budget)
    {
        memoryUsage = hr >= 0 ? usage : 0;
        memoryBudget = hr >= 0 ? budget : 0;
    }

    private void ResetDeviceMeasurements()
    {
        memoryUsage = memoryBudget = 0;
        nextMemorySample = 0;
        submissionMs = 0;
        hasSubmissionSample = false;
        slowFrames = fastFrames = 0;
        // Preserve the conservative adaptive tier and lifetime draw counters.
        // The next actual draw starts fresh per-device measurements.
    }

    public bool IsHardwareAccelerated { get; private set; }
    public bool IsReady => device != IntPtr.Zero && !deviceLost && !disposed && !releasingDevice;
    public int LastError { get; private set; }
    public int PaneCount => panes.Count;

    // Lifetime notifications for bindings: a host foreground must never stay transparent over a pane that is gone.
    internal event Action? DeviceLost;
    internal event Action? Releasing;

    public CompositionGlassRenderer(bool allowSoftware = false)
    {
        this.allowSoftware = allowSoftware;
        Initialize();
    }

    private void Initialize()
    {
        IsHardwareAccelerated = false;
        if (!OperatingSystem.IsWindowsVersionAtLeast(10, 0, 22000) || !Environment.Is64BitProcess)
        { LastError = unchecked((int)0x80004001); return; }
        try
        {
            LastError = Native.CreateDevice(allowSoftware, out device, out var hardware);
            IsHardwareAccelerated = LastError >= 0 && hardware;
        }
        catch (Exception ex) when (ex is DllNotFoundException or EntryPointNotFoundException or BadImageFormatException)
        { LastError = ex.HResult; }
    }

    // Recovery deliberately invalidates old pane handles; hosts must reattach.
    public bool TryRecover()
    {
        CheckThread();
        if (disposed || releasingDevice) return false;
        if (IsReady) return true;
        if (Environment.TickCount64 < retryAfter) return false;
        retryAfter = Environment.TickCount64 + 5000;
        ReleaseDevice();
        // A foreground fallback callback may dispose this renderer synchronously.
        if (disposed) return false;
        deviceLost = false;
        Initialize();
        return IsReady;
    }

    private bool Result(int hr)
    {
        LastError = hr;
        if (hr == unchecked((int)0x887A0005) || hr == unchecked((int)0x887A0007) ||
            hr == unchecked((int)0x887A0006) || hr == unchecked((int)0x8899000C))
        {
            bool first = !deviceLost;
            deviceLost = true;
            if (first)
            {
                ResetDeviceMeasurements();
                NotifyAll(DeviceLost);
            }
        }
        return hr >= 0;
    }

    internal void CheckThread()
    {
        if (thread != Environment.CurrentManagedThreadId)
            throw new InvalidOperationException("Composition resources belong to their creating UI thread.");
    }

    public CompositionGlassPane? Attach(IntPtr hwnd)
    {
        CheckThread();
        if (!IsReady || hwnd == IntPtr.Zero || panes.Count >= 32 || panes.Any(p => p.Window == hwnd)) return null;
        if (Native.GetWindowThreadProcessId(hwnd, out var pid) != Native.GetCurrentThreadId() ||
            pid != (uint)Environment.ProcessId) return null;
        if (!Result(Native.CreatePane(device, hwnd, out var handle)) || handle == IntPtr.Zero) return null;
        var pane = new CompositionGlassPane(this, hwnd, handle);
        panes.Add(pane);
        return pane;
    }

    private static bool ValidStyle(CompositionGlassStyle? style)
    {
        if (style is null) return false;
        static bool Unit(float value) => float.IsFinite(value) && value >= 0 && value <= 1;
        return Unit(style.Opacity) && float.IsFinite(style.Radius) && style.Radius >= 0 && style.Radius <= 4096 &&
            Unit(style.Gloss) && Unit(style.Rim) && float.IsFinite(style.Blur) && style.Blur >= 0 && style.Blur <= 256 &&
            Unit(style.Refraction) && Unit(style.Dispersion) && Unit(style.Microtexture) && Unit(style.Depth) &&
            Unit(style.InteractiveLight) && Unit(style.LightX) && Unit(style.LightY);
    }

    internal bool IsWindowAlive(IntPtr hwnd) => Native.IsWindow(hwnd);

    internal bool Render(CompositionGlassPane pane, IntPtr handle, Size size, CompositionGlassStyle style)
    {
        CheckThread();
        if (!IsReady || !panes.Contains(pane) || !Native.IsWindow(pane.Window) ||
            size.Width < 1 || size.Height < 1 || size.Width > 4096 || size.Height > 4096 ||
            (long)size.Width * size.Height > 8388608 || !ValidStyle(style)) { rejected++; return false; }
        // Global surface budget: at most 16M pixels across all panes.
        long total = panes.Sum(p => p == pane ? (long)size.Width * size.Height : p.PixelCount);
        if (total > 16777216) { rejected++; return false; }
        var watch = System.Diagnostics.Stopwatch.StartNew();
        bool high = adaptiveTier == GlassTier.High;
        bool medium = adaptiveTier >= GlassTier.Medium;
        if (!Result(Native.SetOptics(handle, medium ? style.Blur * (high ? 1 : .5f) : 0, high ? style.Refraction : 0)) ||
            !Result(Native.SetFinish(handle, high ? style.Dispersion : 0, medium ? style.Microtexture : 0,
                medium ? style.Depth : 0, high ? style.InteractiveLight : 0, style.LightX, style.LightY))) return false;
        var ok = Result(Native.Render(handle, (uint)size.Width, (uint)size.Height,
            (uint)(style.Tint.ToArgb() & 0xffffff), style.Opacity, style.Radius, medium ? style.Gloss : 0, medium ? style.Rim : 0));
        if (ok) { renders++; Observe(watch.Elapsed.TotalMilliseconds); }
        else rejected++;
        return ok;
    }

    internal bool Upload(CompositionGlassPane pane, IntPtr handle, Image? source)
    {
        CheckThread();
        if (!IsReady || !panes.Contains(pane) || !Native.IsWindow(pane.Window)) return false;
        if (source == null)
        {
            if (!Result(Native.SetBackdrop(handle, IntPtr.Zero, 0, 0, 0))) return false;
            pane.BackdropPixelCount = 0;
            return true;
        }
        double fit = Math.Min(1d, 1024d / Math.Max(source.Width, source.Height));
        var width = Math.Max(1, (int)(source.Width * fit));
        var height = Math.Max(1, (int)(source.Height * fit));
        if (panes.Sum(p => p == pane ? (long)width * height : p.BackdropPixelCount) > 4194304) return false;
        using var copy = new Bitmap(width, height, PixelFormat.Format32bppPArgb);
        using (var g = Graphics.FromImage(copy))
        {
            g.CompositingMode = CompositingMode.SourceCopy;
            g.InterpolationMode = InterpolationMode.HighQualityBilinear;
            g.DrawImage(source, new Rectangle(0, 0, width, height));
        }
        var data = copy.LockBits(new Rectangle(0, 0, width, height), ImageLockMode.ReadOnly, PixelFormat.Format32bppPArgb);
        try
        {
            if (data.Stride != width * 4) return false;
            if (!Result(Native.SetBackdrop(handle, data.Scan0, (uint)width, (uint)height, (uint)data.Stride))) return false;
            pane.BackdropPixelCount = (long)width * height;
            return true;
        }
        finally { copy.UnlockBits(data); }
    }

    internal void Remove(CompositionGlassPane pane, IntPtr handle)
    {
        CheckThread();
        if (panes.Remove(pane) && handle != IntPtr.Zero) Native.DestroyPane(handle);
    }

    public void Dispose()
    {
        CheckThread();
        if (disposed) return;
        disposed = true;
        ReleaseDevice();
    }

    private void ReleaseDevice()
    {
        // A callback can dispose the renderer while recovery is releasing it.
        // The outer release owns cleanup and no new pane may be attached here.
        if (releasingDevice) return;
        releasingDevice = true;
        try
        {
            try { NotifyAll(Releasing); }
            finally
            {
                foreach (var pane in panes.ToArray()) pane.Dispose();
                if (device != IntPtr.Zero) { Native.DestroyDevice(device); device = IntPtr.Zero; }
            }
        }
        finally
        {
            ResetDeviceMeasurements();
            releasingDevice = false;
        }
    }

    // Each binding owns its own foreground fallback. One consumer's failure
    // must not prevent the remaining consumers from restoring their surfaces.
    private static void NotifyAll(Action? notification)
    {
        if (notification is null) return;
        List<Exception>? errors = null;
        foreach (Action handler in notification.GetInvocationList())
        {
            try { handler(); }
            catch (Exception ex) { (errors ??= new()).Add(ex); }
        }
        if (errors is not null) throw new AggregateException("Composition lifetime notification failed.", errors);
    }

    private static class Native
    {
        private const string Dll = "Opsis.UI.Composition.Native.dll";
        [DllImport(Dll, EntryPoint="OG_CreateDevice", ExactSpelling=true)]
        [DefaultDllImportSearchPaths(DllImportSearchPath.AssemblyDirectory | DllImportSearchPath.System32)]
        internal static extern int CreateDevice([MarshalAs(UnmanagedType.Bool)] bool allowSoftware, out IntPtr device, [MarshalAs(UnmanagedType.Bool)] out bool hardware);
        [DllImport(Dll, EntryPoint="OG_CreatePane", ExactSpelling=true)]
        [DefaultDllImportSearchPaths(DllImportSearchPath.AssemblyDirectory | DllImportSearchPath.System32)]
        internal static extern int CreatePane(IntPtr device, IntPtr hwnd, out IntPtr pane);
        [DllImport(Dll, EntryPoint="OG_Render", ExactSpelling=true)]
        [DefaultDllImportSearchPaths(DllImportSearchPath.AssemblyDirectory | DllImportSearchPath.System32)]
        internal static extern int Render(IntPtr pane, uint width, uint height, uint rgb, float opacity, float radius, float gloss, float rim);
        [DllImport(Dll, EntryPoint="OG_SetBackdrop", ExactSpelling=true)]
        [DefaultDllImportSearchPaths(DllImportSearchPath.AssemblyDirectory | DllImportSearchPath.System32)]
        internal static extern int SetBackdrop(IntPtr pane, IntPtr data, uint width, uint height, uint stride);
        [DllImport(Dll, EntryPoint="OG_SetOptics", ExactSpelling=true)]
        [DefaultDllImportSearchPaths(DllImportSearchPath.AssemblyDirectory | DllImportSearchPath.System32)]
        internal static extern int SetOptics(IntPtr pane, float blur, float refraction);
        [DllImport(Dll, EntryPoint="OG_SetFinish", ExactSpelling=true)]
        [DefaultDllImportSearchPaths(DllImportSearchPath.AssemblyDirectory | DllImportSearchPath.System32)]
        internal static extern int SetFinish(IntPtr pane, float dispersion,float texture,float depth,float light,float x,float y);
        [DllImport(Dll, EntryPoint="OG_QueryMemory", ExactSpelling=true)]
        [DefaultDllImportSearchPaths(DllImportSearchPath.AssemblyDirectory | DllImportSearchPath.System32)]
        internal static extern int QueryMemory(IntPtr device, out ulong usage, out ulong budget);
        [DllImport(Dll, EntryPoint="OG_DestroyPane", ExactSpelling=true)]
        [DefaultDllImportSearchPaths(DllImportSearchPath.AssemblyDirectory | DllImportSearchPath.System32)]
        internal static extern void DestroyPane(IntPtr pane);
        [DllImport(Dll, EntryPoint="OG_DestroyDevice", ExactSpelling=true)]
        [DefaultDllImportSearchPaths(DllImportSearchPath.AssemblyDirectory | DllImportSearchPath.System32)]
        internal static extern void DestroyDevice(IntPtr device);
        [DllImport("user32.dll")] internal static extern uint GetWindowThreadProcessId(IntPtr hwnd, out uint pid);
        [DllImport("kernel32.dll")] internal static extern uint GetCurrentThreadId();
        [DllImport("user32.dll")] [return: MarshalAs(UnmanagedType.Bool)] internal static extern bool IsWindow(IntPtr hwnd);
    }
}

public sealed record CompositionDiagnostics(bool Ready,bool HardwareAccelerated,int PaneCount,
    long SurfacePixels,long BackdropPixels,long SuccessfulRenders,long RejectedRenders,
    double SubmissionMilliseconds,ulong LocalVideoMemoryUsage,ulong LocalVideoMemoryBudget,
    GlassTier AdaptiveTier,int LastHResult);

public sealed class CompositionGlassPane : IDisposable
{
    private readonly CompositionGlassRenderer owner;
    private IntPtr handle;
    private Size size;
    private CompositionGlassStyle? style;
    private GlassTier renderedTier;
    internal CompositionGlassPane(CompositionGlassRenderer owner, IntPtr hwnd, IntPtr handle)
    { this.owner = owner; Window = hwnd; this.handle = handle; }
    public IntPtr Window { get; }
    internal long PixelCount => (long)size.Width * size.Height;
    internal long BackdropPixelCount { get; set; }
    public bool IsAttached => handle != IntPtr.Zero && owner.IsReady;

    /// <summary>Copies an explicitly supplied image; caller retains ownership. Null clears the backdrop.</summary>
    public bool SetBackdrop(Image? source)
    {
        owner.CheckThread();
        if (!IsAttached || !owner.Upload(this, handle, source)) return false;
        style = null; // redraw even if size and style values did not change
        return true;
    }

    public bool Render(Size nextSize, CompositionGlassStyle nextStyle)
    {
        owner.CheckThread();
        ArgumentNullException.ThrowIfNull(nextStyle);
        if (!IsAttached) return false;
        if (size == nextSize && style == nextStyle && renderedTier == owner.AdaptiveTier && owner.IsWindowAlive(Window)) return true;
        // Native optics and finish setters may succeed before drawing fails.
        // Never reuse a previous cache entry after an unsuccessful attempt.
        style = null;
        var attemptedTier = owner.AdaptiveTier;
        if (!owner.Render(this, handle, nextSize, nextStyle)) return false;
        renderedTier = attemptedTier;
        size = nextSize; style = nextStyle;
        return true;
    }
    public void Dispose()
    {
        owner.CheckThread();
        if (handle == IntPtr.Zero) return;
        owner.Remove(this, handle);
        handle = IntPtr.Zero;
        size = Size.Empty; style = null; BackdropPixelCount = 0;
    }
}
