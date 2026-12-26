using System.Drawing.Drawing2D;

namespace Opsis.UI;

/// <summary>
/// Thin rounded track with an accent fill and a round thumb. The mouse takes the focus; arrows move by <see cref="SmallChange"/>,
/// PageUp/PageDown by <see cref="LargeChange"/>, Home/End jump to the ends, the wheel moves it while it has the focus (so it never steals the
/// scrolling of a page), and <see cref="ValueChanged"/> is raised only when the value really changes. Mirrors for right-to-left.
/// </summary>
public class FlatSlider : Control, IScaledControl
{
    private const float BaseThumb = 7f;
    private const float BaseTrack = 4f;
    private int minimum;
    private int maximum = 100;
    private int value;
    private int smallChange = 1;
    private int largeChange;
    private bool dragging;
    private bool hot;
    private readonly Tween hover = new();

    public event EventHandler? ValueChanged;

    /// <summary>Raised only when the USER moved the slider (mouse, keys, wheel), after <see cref="ValueChanged"/>; not for code that sets <see cref="Value"/>. Same meaning as TrackBar.Scroll.</summary>
    public event EventHandler? Scroll;

    /// <summary>Kept for TrackBar-style code; tick marks are not drawn.</summary>
    public int TickFrequency { get; set; }

    public FlatSlider()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw | ControlStyles.Selectable, true);
        TabStop = true;
        Height = 26;
        Width = 300;
        Cursor = Cursors.Hand;
        hover.Changed = Invalidate;
    }

    public virtual float ScaleFactor => DeviceDpi / 96f;

    private float ThumbRadius => BaseThumb * ScaleFactor;
    private float TrackHeight => BaseTrack * ScaleFactor;
    private float EffectiveRadius => Math.Min(ThumbRadius, Math.Min(Width, Height) / 2f);
    private bool Rtl => RightToLeft == RightToLeft.Yes;

    public int Minimum { get => minimum; set => SetRange(value, Math.Max(value, maximum)); }
    public int Maximum { get => maximum; set => SetRange(Math.Min(minimum, value), value); }

    /// <summary>Step of the arrow keys and of one wheel notch (at least 1).</summary>
    public int SmallChange { get => smallChange; set => smallChange = Math.Max(1, value); }

    /// <summary>Step of PageUp/PageDown; 0 (default) = a tenth of the range.</summary>
    public int LargeChange { get => largeChange; set => largeChange = Math.Max(0, value); }

    public void SetRange(int min, int max)
    {
        minimum = min;
        maximum = Math.Max(min, max);
        Value = Math.Clamp(value, minimum, maximum);
        Invalidate();
    }

    private bool CanInteract => !IsDisposed && !Disposing && Enabled && Visible;

    private void UserSet(long newValue)
    {
        if (!CanInteract) return;
        var before = value;
        Value = (int)Math.Clamp(newValue, (long)minimum, maximum);
        if (value != before && CanInteract) Scroll?.Invoke(this, EventArgs.Empty);
    }

    public int Value
    {
        get => value;
        set
        {
            var clamped = Math.Clamp(value, minimum, maximum);
            if (clamped == this.value) return;
            this.value = clamped;
            Invalidate();
            AccessibilityNotifyClients(AccessibleEvents.ValueChange, -1);
            ValueChanged?.Invoke(this, EventArgs.Empty);
        }
    }

    protected override AccessibleObject CreateAccessibilityInstance() => new Accessibility.ValueObject(this, AccessibleRole.Slider,
        () => Value.ToString(System.Globalization.CultureInfo.CurrentCulture),
        text => { if (int.TryParse(text, out var v)) Value = v; });

    /// <summary>The x position of the thumb centre.</summary>
    public float ThumbX
    {
        get
        {
            var radius = EffectiveRadius;
            var usable = Width - radius * 2;
            if (usable <= 0) return Width / 2f;
            var frac = maximum > minimum ? ((double)value - minimum) / ((double)maximum - minimum) : 0;
            if (Rtl) frac = 1 - frac;
            return radius + (float)(frac * usable);
        }
    }

    private int ValueFromX(int x)
    {
        var radius = EffectiveRadius;
        var usable = Width - radius * 2;
        if (usable <= 0) return value;
        var frac = Math.Clamp(((double)x - radius) / usable, 0, 1);
        if (Rtl) frac = 1 - frac;
        return (int)Math.Clamp((long)minimum + (long)Math.Round((double)frac * ((long)maximum - minimum)), (long)minimum, maximum);
    }

    protected override bool IsInputKey(Keys keyData) =>
        (keyData & ~Keys.Shift) is Keys.Left or Keys.Right or Keys.Up or Keys.Down or Keys.Home or Keys.End or Keys.PageUp or Keys.PageDown || base.IsInputKey(keyData);

    protected override void OnMouseEnter(EventArgs e)
    {
        hot = true;
        base.OnMouseEnter(e);
        if (hot && CanInteract) hover.To(1f, OpsisTokens.DurationFast);
    }

    protected override void OnMouseLeave(EventArgs e)
    {
        hot = false;
        base.OnMouseLeave(e);
        if (!hot && CanInteract) hover.To(0f, OpsisTokens.DurationFast);
    }

    protected override void OnVisibleChanged(EventArgs e)
    {
        base.OnVisibleChanged(e);
        if (!Visible && !IsDisposed && !Disposing) { EndDrag(); hot = false; hover.Snap(0); }
    }

    protected override void OnHandleDestroyed(EventArgs e)
    {
        dragging = hot = false;
        hover.Snap(0);
        base.OnHandleDestroyed(e);
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing) { dragging = hot = false; hover.Changed = null; hover.Stop(); }
        base.Dispose(disposing);
    }

    protected override void OnGotFocus(EventArgs e) { base.OnGotFocus(e); Invalidate(); }
    protected override void OnLostFocus(EventArgs e) { base.OnLostFocus(e); Invalidate(); }

    protected override void OnKeyDown(KeyEventArgs e)
    {
        base.OnKeyDown(e);
        if (!CanInteract || !Focused || e.Handled || e.Control || e.Alt) return;
        var big = largeChange > 0 ? largeChange : Math.Max(1L, ((long)maximum - minimum) / 10);
        var left = Rtl ? 1 : -1;
        long? next = e.KeyCode switch
        {
            Keys.Left => (long)value + (long)left * smallChange,
            Keys.Right => (long)value - (long)left * smallChange,
            Keys.Down => (long)value - smallChange,
            Keys.Up => (long)value + smallChange,
            Keys.PageDown => (long)value - big,
            Keys.PageUp => (long)value + big,
            Keys.Home => minimum,
            Keys.End => maximum,
            _ => null
        };
        if (next is null) return;
        e.Handled = e.SuppressKeyPress = true;
        UserSet(next.Value);
    }

    protected override void OnMouseWheel(MouseEventArgs e)
    {
        if (!CanInteract || !Focused)
        {
            base.OnMouseWheel(e);        // not focused: the page keeps scrolling
            return;
        }
        if (e is HandledMouseEventArgs handled) handled.Handled = true;
        var notches = e.Delta / 120;
        if (notches == 0) notches = Math.Sign(e.Delta);
        UserSet((long)value + (long)notches * smallChange);
    }

    protected override void OnMouseDown(MouseEventArgs e)
    {
        base.OnMouseDown(e);
        if (!CanInteract || e.Button != MouseButtons.Left) return;
        Focus();
        if (!CanInteract || !IsHandleCreated) return;
        Capture = true;
        // Focus and capture changes can synchronously hide, disable or
        // dispose the control. Do not start a stale drag in that case.
        if (!CanInteract || !IsHandleCreated)
        {
            if (!IsDisposed && !Disposing && IsHandleCreated && Capture) Capture = false;
            return;
        }
        dragging = Capture;
        if (dragging) UserSet(ValueFromX(e.X));
        if (!IsDisposed && !Disposing) Invalidate();
    }

    protected override void OnMouseMove(MouseEventArgs e)
    {
        base.OnMouseMove(e);
        if (dragging && CanInteract && IsHandleCreated && Capture) UserSet(ValueFromX(e.X));
    }

    protected override void OnMouseUp(MouseEventArgs e)
    {
        base.OnMouseUp(e);
        if (e.Button == MouseButtons.Left) EndDrag();
    }

    private void EndDrag()
    {
        if (!dragging) return;
        dragging = false;
        if (!IsDisposed && !Disposing && IsHandleCreated && Capture) Capture = false;
        if (!IsDisposed && !Disposing) Invalidate();
    }

    protected override void OnMouseCaptureChanged(EventArgs e)
    {
        if (dragging && (!IsHandleCreated || !Capture)) { dragging = false; Invalidate(); }
        base.OnMouseCaptureChanged(e);
    }

    protected override void OnEnabledChanged(EventArgs e)
    {
        if (!Enabled) { EndDrag(); hot = false; hover.Snap(0); }
        base.OnEnabledChanged(e);
        Invalidate();
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        var t = OpsisTheme.Current;
        var g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        bool contrast = OpsisTokens.HighContrast;
        if (contrast) g.Clear(SystemColors.Window);
        else FlatDraw.ClearBackdrop(g, this);

        if (Width <= 0 || Height <= 0) return;
        var surface = contrast ? SystemColors.Window : t.Surface;
        var trackColor = contrast ? SystemColors.WindowText : t.Border;
        var accent = contrast ? (Enabled ? SystemColors.Highlight : SystemColors.GrayText)
            : Enabled ? t.Accent : t.TextMuted;
        var radius = EffectiveRadius;
        var trackH = Math.Min(Height, Math.Max(2, (int)TrackHeight));
        var midY = Height / 2f;
        var track = new Rectangle((int)radius, (int)(midY - trackH / 2f), Math.Max(1, (int)(Width - radius * 2)), trackH);
        using (var path = FlatDraw.Rounded(track, trackH / 2)) using (var brush = new SolidBrush(trackColor)) g.FillPath(brush, path);

        var thumbX = ThumbX;
        var fill = Rtl
            ? new Rectangle((int)thumbX, track.Y, Math.Max(0, (int)(Width - radius - thumbX)), trackH)
            : new Rectangle((int)radius, track.Y, Math.Max(0, (int)(thumbX - radius)), trackH);
        if (fill.Width > 1)
            using (var path = FlatDraw.Rounded(fill, trackH / 2)) using (var brush = new SolidBrush(accent)) g.FillPath(brush, path);

        var amount = Enabled && !contrast ? (dragging ? 1f : hover.Value * .42f) : 0f;
        var thumbFill = FlatDraw.Blend(surface, accent, amount);
        if (contrast && Enabled && dragging) thumbFill = accent;
        using (var brush = new SolidBrush(thumbFill)) g.FillEllipse(brush, thumbX - radius, midY - radius, radius * 2, radius * 2);
        if (radius > 1)
        {
            using var pen = new Pen(accent, Math.Min(radius, 2f * ScaleFactor));
            g.DrawEllipse(pen, thumbX - radius + 1, midY - radius + 1, radius * 2 - 2, radius * 2 - 2);
        }
        if (Focused && ShowFocusCues)
            using (var ring = new Pen(contrast ? SystemColors.WindowText : FlatDraw.ReadableForeground(t.Accent, FlatDraw.Backdrop(this), 3), Math.Max(1f, 1.5f * ScaleFactor)) { DashStyle = DashStyle.Dot })
                g.DrawEllipse(ring, thumbX - radius - 3, midY - radius - 3, radius * 2 + 6, radius * 2 + 6);
    }
}
