using System.Runtime.InteropServices;

namespace Opsis.UI.Composition;

/// <summary>
/// Optional binding for an existing desktop widget/form. Does not change its TransparencyKey,
/// BackColor, Opacity, input handling, or settings. The caller must switch its own foreground
/// to transparent pixels only while Active is true and restore the previous opaque look on false.
/// One host owns one binding per form; never use alongside the legacy pane binder.
/// All methods, events and disposal belong to the creating UI thread.
/// </summary>
public sealed class CompositionPaneBinding : IDisposable
{
    private readonly Form form;
    private readonly CompositionGlassRenderer renderer;
    private readonly Func<GlassState> state;
    private readonly Func<GlassState, CompositionGlassStyle> style;
    private readonly Func<bool> enabled;
    private PaneWindow? window;
    private CompositionGlassPane? pane;
    private bool disposed, active, syncing, releasing;
    // A queued callback from an old HWND must not mutate a newly created pane.
    private int handleEpoch;
    private long lastFrame;
    private int queued;
    private bool deferredSync;

    public CompositionPaneBinding(Form form, CompositionGlassRenderer renderer,
        Func<GlassState> state, Func<GlassState, CompositionGlassStyle> style, Func<bool> enabled)
    {
        this.form = form ?? throw new ArgumentNullException(nameof(form));
        this.renderer = renderer ?? throw new ArgumentNullException(nameof(renderer));
        this.state = state ?? throw new ArgumentNullException(nameof(state));
        this.style = style ?? throw new ArgumentNullException(nameof(style));
        this.enabled = enabled ?? throw new ArgumentNullException(nameof(enabled));
        renderer.CheckThread();
        form.HandleCreated += Changed;
        form.HandleDestroyed += HandleDestroyed;
        form.LocationChanged += Changed;
        form.SizeChanged += Changed;
        form.VisibleChanged += Changed;
        form.DpiChanged += Changed;
        form.Disposed += FormDisposed;
        renderer.DeviceLost += QueueSync;
        renderer.Releasing += RendererReleasing;
    }

    public bool Active => active;
    public event Action<bool>? ActiveChanged;

    private void SetActive(bool value)
    {
        if (active == value) return;
        active = value;
        if (ActiveChanged is not { } subscribers) return;
        List<Exception>? failures = null;
        foreach (Action<bool> subscriber in subscribers.GetInvocationList())
        {
            // A true notification may synchronously dispose the binding,
            // which restores the foreground and publishes false. Never
            // deliver a stale activation after that nested deactivation.
            if (active != value) break;
            try { subscriber(value); }
            catch (Exception ex) { (failures ??= new()).Add(ex); }
        }
        // Every remaining foreground owner gets the fallback notification
        // even if an earlier listener throws. Preserve the existing single
        // exception contract for hosts which handle activation failures.
        if (failures is { Count: 1 })
            System.Runtime.ExceptionServices.ExceptionDispatchInfo.Capture(failures[0]).Throw();
        if (failures is { Count: > 1 })
            throw new AggregateException("Composition activation notification failed.", failures);
    }

    private void Changed(object? sender, EventArgs args) => QueueSync();
    private void HandleDestroyed(object? sender, EventArgs args)
    {
        Release();
    }
    private void FormDisposed(object? sender, EventArgs args) => Dispose();
    // Restore the foreground before invalidating device resources; post a fresh sync.
    private void RendererReleasing() { Release(); QueueSync(); }

    // Geometry changes can arrive in a burst during drag or DPI changes.
    private void QueueSync()
    {
        if (disposed || releasing || form.IsDisposed || !form.IsHandleCreated ||
            Interlocked.Exchange(ref queued, 1) != 0) return;
        int epoch = handleEpoch;
        try { form.BeginInvoke(new Action(() =>
        {
            if (disposed || epoch != handleEpoch) return;
            Interlocked.Exchange(ref queued, 0);
            // A nested message pump can consume this ticket during a host
            // callback. Defer it until the outer operation exits, rather
            // than losing it to Sync's reentrancy guard or reposting in a loop.
            if (syncing) { deferredSync = true; return; }
            Sync();
        })); }
        catch (InvalidOperationException) { Interlocked.Exchange(ref queued, 0); }
    }

    private void FinishSync()
    {
        syncing = false;
        if (!deferredSync) return;
        deferredSync = false;
        QueueSync();
    }

    private bool HasUsableHost => !disposed && !releasing && !form.IsDisposed && !form.Disposing &&
        form.IsHandleCreated && form.Visible && form.WindowState != FormWindowState.Minimized;

    private bool CanRender(GlassState current)
    {
        if (!HasUsableHost || !current.Active || current.Tier is not (GlassTier.Medium or GlassTier.High) ||
            !enabled() || !HasUsableHost) return false;
        return PolicyPermits(current) && HasUsableHost;
    }

    private static bool PolicyPermits(GlassState current)
    {
        var limits = GlassEnvironment.RuntimeLimits;
        // An old host snapshot must not re-enable optical effects after the
        // live governor lowered its tier. Let the host supply a freshly
        // resolved style rather than silently render a high-tier style.
        return !limits.Suspend && current.Tier <= limits.MaximumTier &&
            current.Tier <= GlassState.ParseTier("Auto") &&
            !GlassEnvironment.HighContrast && GlassEnvironment.TransparencyEnabled;
    }

    /// <summary>Call after host quality/visibility changes; no polling is performed.</summary>
    public bool Sync()
    {
        renderer.CheckThread();
        if (disposed || syncing || releasing) return false;
        syncing = true;
        try { return SyncCore(); }
        catch (Exception syncError)
        {
            // A host callback can fail after a pane was created or activated.
            // Restore the fallback and retain both errors if cleanup also fails.
            try { Release(); }
            catch (Exception releaseError) { throw new AggregateException(syncError, releaseError); }
            throw;
        }
        finally { FinishSync(); }
    }

    private bool SyncCore()
    {
        // Hidden, minimized or destroyed hosts do not need a state/style
        // callback. In particular a host callback must not recreate its HWND.
        if (!HasUsableHost) { Release(); return false; }
        var current = state();
        if (!CanRender(current))
        { Release(); return false; }

        if (!renderer.IsReady)
        {
            Release();
            if (!HasUsableHost || !renderer.TryRecover() || !HasUsableHost) return false;
        }
        if (pane is not { IsAttached: true })
        {
            Release();
            if (!CanRender(current) || !renderer.IsReady) return false;
            window = new PaneWindow();
            pane = renderer.Attach(window.Handle);
            if (pane == null) { Release(); return false; }
        }
        var nextStyle = style(current);
        if (!CanRender(current) || pane is not { IsAttached: true } || window is null)
        { Release(); return false; }
        var renderedPane = pane;
        var renderedWindow = window;
        var hostHandle = form.Handle;
        int epoch = handleEpoch;
        var bounds = form.Bounds;
        bool StillOwnsPane() => epoch == handleEpoch && HasUsableHost && renderer.IsReady &&
            ReferenceEquals(pane, renderedPane) && renderedPane.IsAttached &&
            ReferenceEquals(window, renderedWindow) && form.Handle == hostHandle;
        if (!renderedPane.Render(bounds.Size, nextStyle) || !StillOwnsPane())
        { Release(); return false; }
        // Native positioning can dispatch window messages synchronously.
        // Never publish activation for a pane/host released in those callbacks.
        if (!SetWindowPos(renderedWindow.Handle, hostHandle, bounds.X, bounds.Y, bounds.Width, bounds.Height,
            0x0010u | 0x0040u) || !StillOwnsPane() ||
            !PolicyPermits(current) || !StillOwnsPane()) { Release(); return false; }
        bool wasActive = active;
        SetActive(true);
        // Activation callbacks may hide the host or change its live policy
        // while a nested Sync is suppressed by the reentrancy guard.
        if (!active || !StillOwnsPane() ||
            (!wasActive && (!CanRender(current) || !StillOwnsPane())))
        { Release(); return false; }
        return true;
    }

    /// <summary>Optional host-supplied crop of the wallpaper behind this form.
    /// Returns false when throttled, inactive, or unavailable. No ownership transfer.</summary>
    public bool SubmitBackdrop(Image? frame)
    {
        renderer.CheckThread();
        if (disposed || syncing || releasing || !Active || pane == null) return false;
        syncing = true;
        try
        {
            var current = state();
            // The state/policy delegates may dispose the binding synchronously.
            if (!CanRender(current) || pane is not { IsAttached: true }) { Release(); return false; }
            long now = Environment.TickCount64;
            if (frame != null && now - lastFrame < (current.Tier == GlassTier.High ? 100 : 200)) return false;
            if (!pane.SetBackdrop(frame)) { Release(); return false; }
            lastFrame = now;
            return SyncCore();
        }
        catch (Exception uploadError)
        {
            try { Release(); }
            catch (Exception releaseError) { throw new AggregateException(uploadError, releaseError); }
            throw;
        }
        finally { FinishSync(); }
    }

    private void Release()
    {
        if (releasing) return;
        releasing = true;
        // Invalidate queued work even when this is a same-HWND release (hide,
        // fallback or explicit Sync). An older callback must not clear a newer ticket.
        unchecked { handleEpoch++; }
        // A subscriber failure must not leak the native pane or HWND.
        try { SetActive(false); } // restore foreground first
        finally
        {
            try { pane?.Dispose(); }
            finally
            {
                pane = null;
                try { window?.Dispose(); }
                finally
                {
                    window = null;
                    lastFrame = 0;
                    Interlocked.Exchange(ref queued, 0);
                    deferredSync = false;
                    releasing = false;
                }
            }
        }
    }

    public void Dispose()
    {
        renderer.CheckThread();
        if (disposed) return;
        disposed = true;
        form.HandleCreated -= Changed;
        form.HandleDestroyed -= HandleDestroyed;
        form.LocationChanged -= Changed;
        form.SizeChanged -= Changed;
        form.VisibleChanged -= Changed;
        form.DpiChanged -= Changed;
        form.Disposed -= FormDisposed;
        renderer.DeviceLost -= QueueSync;
        renderer.Releasing -= RendererReleasing;
        Release();
    }

    [DllImport("user32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool SetWindowPos(IntPtr hwnd, IntPtr after, int x, int y, int width, int height, uint flags);

    private sealed class PaneWindow : NativeWindow, IDisposable
    {
        public PaneWindow() => CreateHandle(new CreateParams
        {
            Caption = "Opsis Signature Glass",
            Style = unchecked((int)0x80000000),
            // NOREDIRECTIONBITMAP, NOACTIVATE, TOOLWINDOW, TRANSPARENT.
            ExStyle = 0x00200000 | 0x08000000 | 0x00000080 | 0x00000020,
            Width = 1, Height = 1
        });
        protected override void WndProc(ref Message m)
        {
            if (m.Msg == 0x84) { m.Result = (IntPtr)(-1); return; } // HTTRANSPARENT
            if (m.Msg == 0x21) { m.Result = (IntPtr)3; return; } // MA_NOACTIVATE
            base.WndProc(ref m);
        }
        public void Dispose() { if (Handle != IntPtr.Zero) DestroyHandle(); }
    }
}
