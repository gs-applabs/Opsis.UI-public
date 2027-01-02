using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using Microsoft.Win32;

namespace Opsis.UI;

/// <summary>
/// Level 2 of Glass: the Windows 11 system backdrop (Mica / Acrylic) behind a form through <c>DwmSetWindowAttribute</c>.
/// The panels on top are painted opaque or soft (see <see cref="GlassPanel"/>) so text stays readable; there is no blur behind each control.
/// </summary>
public static class GlassBackdrop
{
    private const int DWMWA_USE_IMMERSIVE_DARK_MODE = 20, DWMWA_WINDOW_CORNER_PREFERENCE = 33, DWMWA_SYSTEMBACKDROP_TYPE = 38;
    private sealed class WindowLease
    {
        public readonly SystemBackdropLease Material = new();
        public bool Primary, Caption, Busy;
        public int? FrameExtent;
        public Color? BeforeColor;
        public int RecordedMaterial = 1;
    }
    private static readonly ConditionalWeakTable<Form, WindowLease> Windows = new();

    /// <summary>For tests: records the attribute calls instead of making them. (hwnd, attribute, value)</summary>
    public static Action<IntPtr, int, int>? Recorder { get; set; }
    internal static Func<IntPtr, int?>? ReadOverride { get; set; }
    internal static Func<IntPtr, int, bool>? ExtendOverride { get; set; }

    /// <summary>Applies the primary full-frame backdrop, retaining the exact
    /// preceding material. Returns true only for confirmed owned material and frame extension.</summary>
    public static bool Apply(Form form, GlassState state, bool dark)
    {
        ArgumentNullException.ThrowIfNull(form);
        ArgumentNullException.ThrowIfNull(state);
        if (form.IsDisposed || form.Disposing) return false;
        if (form.InvokeRequired) throw new InvalidOperationException("Use the owning window thread.");
        // A caller can retain a GlassState across a lock, contrast or power change.
        // Recheck the live ceiling at the native boundary, without upgrading its tier.
        var limits = GlassEnvironment.RuntimeLimits;
        bool permitted = state.Active && GlassEnvironment.Windows11 &&
            !GlassEnvironment.HighContrast && GlassEnvironment.TransparencyEnabled && !limits.Suspend;
        var ceiling = limits.MaximumTier;
        var kind = permitted && ceiling != GlassTier.Low ? state.Backdrop : BackdropKind.None;
        if (kind == BackdropKind.Acrylic && ceiling == GlassTier.Medium) kind = BackdropKind.Mica;
        if (form.IsDisposed || form.Disposing) return false;
        var hwnd = form.Handle;
        if (form.IsDisposed || form.Disposing || !form.IsHandleCreated) return false;
        if (form.Opacity < 1 || !form.TransparencyKey.IsEmpty) kind = BackdropKind.None;
        int? material = kind switch { BackdropKind.Mica => 2, BackdropKind.Acrylic => 3, _ => null };
        return ApplyOwned(form, hwnd, material, primary: true, dark);
    }

    /// <summary>EPIFANEIA secondary-window material uses the same generation
    /// and ownership table. It cannot replace or release a primary frame.</summary>
    public static bool ApplySecondary(Form form, bool enabled)
    {
        ArgumentNullException.ThrowIfNull(form);
        if (form.IsDisposed || form.Disposing || !form.IsHandleCreated) return false;
        if (form.InvokeRequired) throw new InvalidOperationException("Use the owning window thread.");
        var limits = GlassEnvironment.RuntimeLimits;
        bool permitted = enabled && GlassEnvironment.Windows11 && !GlassEnvironment.HighContrast &&
            GlassEnvironment.TransparencyEnabled && !limits.Suspend && limits.MaximumTier != GlassTier.Low &&
            form.Opacity == 1 && form.TransparencyKey.IsEmpty;
        if (form.IsDisposed || form.Disposing || !form.IsHandleCreated) return false;
        int? material = permitted ? (limits.MaximumTier == GlassTier.Medium ? 2 : 3) : null;
        return ApplyOwned(form, form.Handle, material, primary: false, dark: false);
    }

    /// <summary>Apply a top-only material to an opted-in custom caption.
    /// The caller retains its foreground painting. Null releases this caption's
    /// request without touching an independent full-frame or secondary owner.</summary>
    public static bool ApplyCaption(Form form, int? material, int top)
    {
        ArgumentNullException.ThrowIfNull(form);
        if (material is not (null or 2 or 3)) throw new ArgumentOutOfRangeException(nameof(material));
        if (top < 0 || top > 1024) throw new ArgumentOutOfRangeException(nameof(top));
        if (form.IsDisposed || form.Disposing || !form.IsHandleCreated) return false;
        if (form.InvokeRequired) throw new InvalidOperationException("Use the owning window thread.");
        var limits = GlassEnvironment.RuntimeLimits;
        if (!GlassEnvironment.Windows11 || GlassEnvironment.HighContrast ||
            !GlassEnvironment.TransparencyEnabled || limits.Suspend ||
            limits.MaximumTier == GlassTier.Low ||
            (material == 3 && limits.MaximumTier == GlassTier.Medium) ||
            form.Opacity != 1 || !form.TransparencyKey.IsEmpty) material = null;
        if (form.IsDisposed || form.Disposing || !form.IsHandleCreated) return false;
        return ApplyOwned(form, form.Handle, material, primary: false, dark: false, caption: true, frameTop: top);
    }

    private static void HandleDestroyed(object? sender, EventArgs e)
    {
        if (sender is not Form form) return;
        form.HandleDestroyed -= HandleDestroyed;
        if (!Windows.TryGetValue(form, out var owner)) return;
        Windows.Remove(form);
        owner.Material.Reset();
        if (!form.IsDisposed && !form.Disposing && owner.BeforeColor is Color old && form.BackColor == Color.Black)
            form.BackColor = old;
    }

    private static bool ApplyOwned(Form form, IntPtr hwnd, int? requested, bool primary, bool dark,
        bool caption = false, int frameTop = -1)
    {
        var owner = Windows.GetValue(form, _ =>
        {
            form.HandleDestroyed += HandleDestroyed;
            return new WindowLease();
        });
        if (owner.Busy) return false;
        bool Current() => !form.IsDisposed && !form.Disposing && form.IsHandleCreated &&
            form.Handle == hwnd && Windows.TryGetValue(form, out var live) && ReferenceEquals(live, owner);
        int? Read()
        {
            if (!Current()) return null;
            int? observed = ReadOverride is { } test ? test(hwnd) :
                Recorder is not null ? owner.RecordedMaterial : ReadNative(hwnd);
            return Current() ? observed : null;
        }
        bool Write(int value)
        {
            if (!Current() || !Set(hwnd, DWMWA_SYSTEMBACKDROP_TYPE, value) || !Current()) return false;
            owner.RecordedMaterial = value;
            return true;
        }
        owner.Busy = true;
        try
        {
            if (primary)
            {
                if (owner.Caption || !Current()) return false;
                Set(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, dark ? 1 : 0);
                if (!Current()) return false;
                Set(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, requested.HasValue ? 2 : 0);
                if (!Current()) return false;
                // An inactive primary call does not release a secondary owner.
                if (requested is null && !owner.Primary) return false;
                if (requested.HasValue) owner.Primary = true;
            }
            else if (caption)
            {
                if (owner.Primary || (requested is null && !owner.Caption)) return false;
                if (requested.HasValue) owner.Caption = true;
            }
            else if (owner.Primary || owner.Caption) return false;

            owner.Material.Refresh(requested, Read(), Write, Read);
            if (!Current()) return false;
            // Keep the existing Acrylic -> Mica fallback for primary frames.
            // Never use it to take over an explicit external material.
            if (primary && requested == 3 && !owner.Material.Yielded &&
                owner.Material.OwnedMaterial != 3)
                owner.Material.Refresh(2, Read(), Write, Read);

            bool ConfirmMaterial() => Current() && requested.HasValue &&
                owner.Material.OwnedMaterial is int owned && Read() == owned && Current();
            bool on = ConfirmMaterial();
            if (!primary && !caption) return on;
            if (on && owner.FrameExtent != frameTop)
            {
                bool extended = Extend(hwnd, frameTop);
                if (!Current()) return false;
                if (extended)
                {
                    owner.FrameExtent = frameTop;
                    // DWM extension may dispatch messages that change the material.
                    // Never advertise a glass foreground over an unconfirmed backdrop.
                    on = ConfirmMaterial();
                }
                else
                {
                    owner.Material.Refresh((int?)null, Read(), Write, Read);
                    on = false;
                }
            }
            if (!Current()) return false;
            if (on && primary)
            {
                owner.BeforeColor ??= form.BackColor;
                if (form.BackColor != Color.Black)
                {
                    form.BackColor = Color.Black;
                    // BackColorChanged is synchronous and may change DWM ownership.
                    on = ConfirmMaterial();
                }
            }
            if (!Current()) return false;
            if (on) return true;
            // Restore only the frame/color this primary call actually acquired.
            if (owner.FrameExtent.HasValue)
            {
                if (owner.FrameExtent == 0 || Extend(hwnd, 0)) owner.FrameExtent = null;
                if (!Current()) return false;
            }
            if (owner.BeforeColor is Color before)
            {
                owner.BeforeColor = null;
                if (form.BackColor == Color.Black) form.BackColor = before;
            }
            if (Current() && requested is null && !owner.Material.OwnsRequest && !owner.FrameExtent.HasValue)
            {
                if (primary) owner.Primary = false;
                if (caption) owner.Caption = false;
            }
            return false;
        }
        finally { owner.Busy = false; }
    }

    private static int? ReadNative(IntPtr hwnd)
    {
        try { return DwmGetWindowAttribute(hwnd, DWMWA_SYSTEMBACKDROP_TYPE, out int value, sizeof(int)) >= 0 && value is >= 0 and <= 4 ? value : null; }
        catch (Exception ex) when (ex is DllNotFoundException or EntryPointNotFoundException) { return null; }
    }

    private static bool Set(IntPtr hwnd, int attribute, int value)
    {
        if (Recorder is { } r) { r(hwnd, attribute, value); return true; }
        try { return DwmSetWindowAttribute(hwnd, attribute, ref value, sizeof(int)) >= 0; }
        catch (Exception ex) when (ex is DllNotFoundException or EntryPointNotFoundException) { return false; }
    }

    private static bool Extend(IntPtr hwnd, int margin)
    {
        if (ExtendOverride is { } test) return test(hwnd, margin);
        if (Recorder is not null) return true;
        var m = margin < 0
            ? new Margins { Left = margin, Right = margin, Top = margin, Bottom = margin }
            : new Margins { Top = margin };
        try { return DwmExtendFrameIntoClientArea(hwnd, ref m) >= 0; }
        catch (Exception ex) when (ex is DllNotFoundException or EntryPointNotFoundException) { return false; }
    }

    [StructLayout(LayoutKind.Sequential)] private struct Margins { public int Left, Right, Top, Bottom; }
    [DllImport("dwmapi.dll")] private static extern int DwmGetWindowAttribute(IntPtr hwnd, int attr, out int value, int size);
    [DllImport("dwmapi.dll")] private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int value, int size);
    [DllImport("dwmapi.dll")] private static extern int DwmExtendFrameIntoClientArea(IntPtr hwnd, ref Margins margins);
}

/// <summary>
/// The Glass switch for a whole app: <see cref="Apply"/> resolves the user's <see cref="GlassSettings"/> against the machine, sets
/// <see cref="OpsisTheme"/> (so every control and every <see cref="OpsisLive"/> binding follows live, no restart) and updates the backdrop of the
/// attached windows. It also follows Windows' "Transparency effects" and High Contrast switches while windows are attached.
/// </summary>
public static class GlassManager
{
    private sealed class Attachment
    {
        public readonly int ThreadId = Environment.CurrentManagedThreadId;
        public int Epoch;
    }
    private static readonly Dictionary<Form, Attachment> Forms = new();
    private static GlassSettings settings = new();
    private static bool hooked;
    private static SynchronizationContext? ui;

    public static event Action? Changed;

    public static GlassSettings Settings => settings;

    /// <summary>Host-provided accent, never sampled from unrelated desktop windows.</summary>
    public static Color? WallpaperAccent { get; private set; }
    public static void SetWallpaperAccent(Color? color)
    {
        if (WallpaperAccent == color) return;
        WallpaperAccent = color;
        if (settings.AdaptiveAccent && settings.AccentColor == null) Refresh();
    }

    /// <summary>
    /// True (default): <see cref="Apply"/>/<see cref="Refresh"/> also install the resulting theme with <see cref="OpsisTheme.Use"/>. An app that owns its own theme
    /// adapter (Opsis: a live adapter on its UiTheme that already reads <see cref="State"/>) sets it to false and only gets the state, the backdrops and <see cref="Changed"/>.
    /// </summary>
    public static bool ManageTheme { get; set; } = true;

    public static GlassState State { get; private set; } = GlassState.Resolve(new GlassSettings());

    /// <summary>Uses the settings now. Safe to call again on every change of the slider or the dropdown.</summary>
    public static void Apply(GlassSettings next)
    {
        ArgumentNullException.ThrowIfNull(next);
        settings = next.Clone();
        Refresh();
    }

    /// <summary>Re-reads the machine (transparency, contrast, tier) and redraws.</summary>
    public static void Refresh()
    {
        State = GlassState.Resolve(settings);
        var palette = OpsisThemes.TryGet(settings.BaseTheme) ?? OpsisPalette.Dark;
        if (ManageTheme) OpsisTheme.Use(State.Active ? new GlassTheme(palette, settings, State) : palette);
        else OpsisTheme.NotifyChanged();
        KeyValuePair<Form, Attachment>[] copy;
        lock (Forms) copy = Forms.ToArray();
        foreach (var pair in copy) ApplyTo(pair.Key, pair.Value);
        Changed?.Invoke();
    }

    /// <summary>Gives a window the backdrop of the current state and keeps it up to date; detaches by itself when the window is disposed.</summary>
    public static void Attach(Form form)
    {
        ArgumentNullException.ThrowIfNull(form);
        if (form.IsDisposed || form.Disposing) return;
        if (form.InvokeRequired) throw new InvalidOperationException("Attach on the owning window thread.");
        var attachment = new Attachment();
        lock (Forms) { if (!Forms.TryAdd(form, attachment)) return; }
        ui ??= SynchronizationContext.Current;
        Hook();
        form.Disposed += OnDisposed;
        form.HandleCreated += OnHandleCreated;
        form.HandleDestroyed += OnHandleDestroyed;
        ApplyTo(form, attachment);
    }

    public static void Detach(Form form)
    {
        lock (Forms) { if (!Forms.Remove(form)) return; if (Forms.Count == 0) { Unhook(); ui = null; } }
        form.Disposed -= OnDisposed;
        form.HandleCreated -= OnHandleCreated;
        form.HandleDestroyed -= OnHandleDestroyed;
        if (!form.IsDisposed && !form.Disposing && form.IsHandleCreated)
            GlassBackdrop.Apply(form, GlassState.Resolve(new GlassSettings()), OpsisTheme.Current.IsDark);
    }

    private static void OnDisposed(object? sender, EventArgs e) { if (sender is Form f) Detach(f); }
    private static void OnHandleCreated(object? sender, EventArgs e) { if (sender is Form f) RefreshAttachedWindow(f); }
    private static void OnHandleDestroyed(object? sender, EventArgs e)
    {
        if (sender is not Form f) return;
        lock (Forms) if (Forms.TryGetValue(f, out var owner)) unchecked { owner.Epoch++; }
    }

    public static int AttachedCount { get { lock (Forms) return Forms.Count; } }

    internal static void RefreshAttachedWindow(Form form)
    {
        Attachment? attachment;
        lock (Forms) Forms.TryGetValue(form, out attachment);
        if (attachment != null) ApplyTo(form, attachment);
    }

    private static void ApplyTo(Form f, Attachment attachment, int? queuedEpoch = null)
    {
        int epoch;
        lock (Forms)
        {
            if (!Forms.TryGetValue(f, out var live) || !ReferenceEquals(live, attachment)) return;
            epoch = attachment.Epoch;
            if (queuedEpoch.HasValue && queuedEpoch.Value != epoch) return;
        }
        if (f.IsDisposed || f.Disposing) return;
        if (Environment.CurrentManagedThreadId != attachment.ThreadId)
        {
            // InvokeRequired can be false before a HWND exists; never create
            // that HWND from a worker. Capture the attachment and generation.
            if (!f.IsHandleCreated) return;
            try { f.BeginInvoke(new Action(() => ApplyTo(f, attachment, epoch))); }
            catch (InvalidOperationException) { }
            return;
        }
        GlassBackdrop.Apply(f, State, OpsisTheme.Current.IsDark);
    }

    private static void Hook() { if (hooked) return; SystemEvents.UserPreferenceChanged += OnPreference; hooked = true; }
    private static void Unhook() { if (!hooked) return; SystemEvents.UserPreferenceChanged -= OnPreference; hooked = false; }

    private static void OnPreference(object? sender, UserPreferenceChangedEventArgs e)
    {
        if (e.Category is not (UserPreferenceCategory.General or UserPreferenceCategory.Color or UserPreferenceCategory.Accessibility or UserPreferenceCategory.VisualStyle)) return;
        if (ui is { } ctx) ctx.Post(_ => Refresh(), null); else Refresh();
    }
}

/// <summary>
/// Levels 1 and 3 of Glass for WinForms: a panel (or a small flyout / tooltip / toast background) painted with tint, an optional blurred backdrop, a rim and a shadow.
/// The blurred bitmap is one bounded cache (rebuilt only when size, tier, blur, tint or backdrop change; debounced while resizing) and is disposed with the panel.
/// </summary>
public class GlassPanel : Panel
{
    private Image? backdrop;
    private IOpsisTheme? previewTheme;
    private Bitmap? cache;
    private (Size, int, int, int, Color, int) cacheKey;
    private bool flyout;
    private readonly System.Windows.Forms.Timer resizeDebounce = new() { Interval = 120 };
    private bool resizing;

    public GlassPanel()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
        resizeDebounce.Tick += (_, _) => { resizeDebounce.Stop(); resizing = false; Invalidate(); };
        OpsisTheme.Changed += OnThemeChanged;
    }

    /// <summary>What is blurred behind the panel: a snapshot of the Opsis wallpaper (the host supplies it). Null = a soft gradient from the theme. The panel does not own or dispose it.</summary>
    public Image? Backdrop { get => backdrop; set { backdrop = value; DropCache(); Invalidate(); } }

    /// <summary>True for tooltips, menus, toasts and overlays: lighter tint, smaller radius, shadow always on.</summary>
    public bool Flyout { get => flyout; set { flyout = value; Invalidate(); } }

    public bool HasCachedBlur => cache != null;
    /// <summary>Optional isolated sample palette; never changes the application theme.</summary>
    public IOpsisTheme? PreviewTheme { get => previewTheme; set { previewTheme = value; DropCache(); Invalidate(); } }
    private IOpsisTheme PanelTheme => previewTheme ?? OpsisTheme.Current;
    private GlassState? PanelGlass => !OpsisTokens.HighContrast && PanelTheme is IGlassTheme { Glass.Active: true } g ? g.Glass : null;

    protected override void OnPaint(PaintEventArgs e)
    {
        var t = PanelTheme;
        var g = e.Graphics;
        var parent = Parent?.BackColor is { A: 255 } p ? p : t.Background;
        g.Clear(parent);
        g.SmoothingMode = SmoothingMode.AntiAlias;
        var glass = PanelGlass;
        var rect = new Rectangle(0, 0, Width - 1, Height - 1);
        if (rect.Width < 4 || rect.Height < 4) return;
        var radius = glass is null ? 0 : Math.Min(Math.Min(rect.Width, rect.Height) / 2, (int)Math.Round((flyout ? glass.CornerRadius * 0.7 : glass.CornerRadius) * (DeviceDpi / 96f)));

        if (glass is { Shadow: > 0 } sh) GlassSurface.PaintShadow(g, rect, radius, sh.Shadow);
        using var path = FlatDraw.Rounded(rect, Math.Max(1, radius));
        if (glass is { BlurPx: > 0 } blur && !resizing)
        {
            var bmp = EnsureCache(blur);
            var old = g.Clip;
            g.SetClip(path, CombineMode.Intersect);
            if (bmp != null) g.DrawImage(bmp, 0, 0, Width, Height);
            else { using var fallback = new SolidBrush(t.Surface); g.FillPath(fallback, path); }
            g.Clip = old;
            old.Dispose();
            using var wash = new SolidBrush(Color.FromArgb(flyout ? 120 : 150, t.Surface));
            g.FillPath(wash, path);
        }
        else
        {
            if (previewTheme != null) { using var fill = new SolidBrush(t.Surface); g.FillPath(fill,path); }
            else FlatDraw.FillSurface(g, path, rect, t.Surface);
        }
        using (var pen = new Pen(t.Border)) g.DrawPath(pen, path);
        if (previewTheme == null) FlatDraw.GlassRim(g, path, rect);
        else if (glass is { Rim: > 0 }) { using var rim = new Pen(Color.FromArgb((int)(110*glass.Rim),t.IsDark ? Color.White : Color.Black)); g.DrawPath(rim,path); }
    }

    private Bitmap? EnsureCache(GlassState glass)
    {
        var key = (Size, glass.BlurPx, (int)glass.Tier, backdrop is null ? 0 : RuntimeHelpers.GetHashCode(backdrop), PanelTheme.Background, PanelTheme.Surface.ToArgb());
        if (cache != null && cacheKey.Equals(key)) return cache;
        DropCache();
        if (Width < 8 || Height < 8) return null;
        var factor = glass.Tier == GlassTier.High ? 4 : 8; // the blur works on a small copy: cheap, and the bounded cache is tiny
        var w = Math.Max(4, Width / factor); var h = Math.Max(4, Height / factor);
        const int maxPixels = 262144;
        var scale = Math.Min(1.0, Math.Sqrt(maxPixels / ((double)w * h)));
        w = Math.Max(1, (int)(w * scale)); h = Math.Max(1, (int)(h * scale));
        var small = new Bitmap(w, h, PixelFormat.Format32bppPArgb);
        using (var sg = Graphics.FromImage(small))
        {
            sg.InterpolationMode = InterpolationMode.HighQualityBilinear;
            if (backdrop != null) sg.DrawImage(backdrop, new Rectangle(0, 0, w, h));
            else
            {
                var t = PanelTheme;
                using var lg = new LinearGradientBrush(new Rectangle(0, 0, w, h), FlatDraw.Blend(t.Background, t.Accent, 0.18), t.Background, 60f);
                sg.FillRectangle(lg, 0, 0, w, h);
            }
        }
        BoxBlur.Apply(small, Math.Max(1, glass.BlurPx / factor));
        cache = small;
        cacheKey = key;
        return cache;
    }

    private void DropCache() { cache?.Dispose(); cache = null; }

    protected override void OnResize(EventArgs eventargs)
    {
        base.OnResize(eventargs);
        resizing = true;               // no blur rebuild per pixel while dragging the border (rule 0.4d)
        resizeDebounce.Stop(); resizeDebounce.Start();
    }

    private void OnThemeChanged()
    {
        if (IsDisposed) return;
        void RefreshPanel() { if (IsDisposed) return; if (PanelGlass is not { BlurPx: > 0 }) DropCache(); Invalidate(); }
        if (InvokeRequired) { try { BeginInvoke(new Action(RefreshPanel)); } catch (InvalidOperationException) { } }
        else RefreshPanel();
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing)
        {
            OpsisTheme.Changed -= OnThemeChanged;
            resizeDebounce.Stop(); resizeDebounce.Dispose();
            DropCache();
        }
        base.Dispose(disposing);
    }
}

/// <summary>Painting helpers for a Glass surface, usable by any owner-drawn window, menu or toast.</summary>
public static class GlassSurface
{
    /// <summary>A soft shadow just outside <paramref name="rect"/> made of a few translucent rings (cheap; no blur).</summary>
    public static void PaintShadow(Graphics g, Rectangle rect, int radius, double depth)
    {
        for (var i = 4; i >= 1; i--)
        {
            var r = Rectangle.Inflate(rect, i, i);
            r.Offset(0, i / 2);
            using var path = FlatDraw.Rounded(r, radius + i);
            using var pen = new Pen(Color.FromArgb((int)(34 * depth / i), 0, 0, 0), 1f);
            g.DrawPath(pen, path);
        }
    }

    /// <summary>Fills a rounded flyout area with the Glass surface colour, border and rim (no blur: for tooltips and menus).</summary>
    public static void PaintFlyout(Graphics g, Rectangle bounds)
    {
        var t = OpsisTheme.Current;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        var rect = new Rectangle(bounds.X, bounds.Y, bounds.Width - 1, bounds.Height - 1);
        using var path = FlatDraw.Rounded(rect, Math.Max(1, FlatDraw.Radius(6)));
        using (var b = new SolidBrush(t.Surface)) g.FillPath(b, path);
        using (var p = new Pen(t.Border)) g.DrawPath(p, path);
        FlatDraw.GlassRim(g, path, rect);
    }
}

/// <summary>A separable box blur on a small bitmap (two passes ~ a gaussian). Works on the locked bits, no per-pixel GDI calls.</summary>
internal static class BoxBlur
{
    public static void Apply(Bitmap bmp, int radius)
    {
        if (radius < 1) return;
        var rect = new Rectangle(0, 0, bmp.Width, bmp.Height);
        var data = bmp.LockBits(rect, ImageLockMode.ReadWrite, PixelFormat.Format32bppPArgb);
        try
        {
            var count = data.Stride / 4 * data.Height;
            var px = new int[count];
            Marshal.Copy(data.Scan0, px, 0, count);
            var tmp = new int[count];
            var stride = data.Stride / 4;
            for (var pass = 0; pass < 2; pass++)
            {
                Pass(px, tmp, bmp.Width, bmp.Height, stride, radius, true);
                Pass(tmp, px, bmp.Width, bmp.Height, stride, radius, false);
            }
            Marshal.Copy(px, 0, data.Scan0, count);
        }
        finally { bmp.UnlockBits(data); }
    }

    private static void Pass(int[] src, int[] dst, int w, int h, int stride, int r, bool horizontal)
    {
        var lines = horizontal ? h : w;
        var len = horizontal ? w : h;
        for (var line = 0; line < lines; line++)
        {
            for (var i = 0; i < len; i++)
            {
                int a = 0, rr = 0, gg = 0, bb = 0, n = 0;
                var from = Math.Max(0, i - r); var to = Math.Min(len - 1, i + r);
                for (var k = from; k <= to; k++)
                {
                    var c = src[horizontal ? line * stride + k : k * stride + line];
                    a += (c >> 24) & 255; rr += (c >> 16) & 255; gg += (c >> 8) & 255; bb += c & 255; n++;
                }
                dst[horizontal ? line * stride + i : i * stride + line] = ((a / n) << 24) | ((rr / n) << 16) | ((gg / n) << 8) | (bb / n);
            }
        }
    }
}
