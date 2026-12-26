using System.Drawing.Drawing2D;

namespace Opsis.UI;

/// <summary>0.5.0: the three GearWin button roles.</summary>
public enum ButtonKind { Secondary, Primary, Danger }

/// <summary>Pill-shaped button. Primary = filled with the accent colour, Danger (0.5.0) = filled red. Tab reaches it, Space / Enter press it, a focus ring shows for keyboard focus. The hover colour uses a critically damped response (instant with reduce motion).</summary>
public class FlatButton : Button, IScaledControl
{
    private bool hot;
    private ButtonKind kind;
    private readonly Tween hover = new();

    /// <summary>An app-defined flag, e.g. "this button only switches pages". The library does not read it.</summary>
    public bool IsNavigation { get; set; }

    public FlatButton()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.Selectable, true);
        TabStop = true;
        FlatStyle = FlatStyle.Flat;
        FlatAppearance.BorderSize = 0;
        AutoSize = true;
        AutoSizeMode = AutoSizeMode.GrowAndShrink;
        Cursor = Cursors.Hand;
        Font = new Font("Segoe UI", 9.5f);
        Padding = new Padding(16, 6, 16, 6);
        Margin = new Padding(0, 3, 8, 3);
        hover.Changed = Invalidate;
    }

    public virtual float ScaleFactor => DeviceDpi / 96f;

    /// <summary>0.5.0: Secondary (default), Primary (accent fill) or Danger (red fill, for destructive actions).</summary>
    public ButtonKind Kind
    {
        get => kind;
        set { if (kind == value) return; kind = value; Invalidate(); }
    }

    /// <summary>0..1 hover blend (spring response using the fast token; instant with reduce motion).</summary>
    public float HoverAmount => Math.Clamp(hover.Value, 0f, 1f);

    public bool Primary
    {
        get => kind == ButtonKind.Primary;
        set { if (Primary == value) return; Kind = value ? ButtonKind.Primary : ButtonKind.Secondary; }
    }

    public void SetPrimary(bool value) => Primary = value;

    public override Size GetPreferredSize(Size proposedSize)
    {
        var text = TextRenderer.MeasureText(Text, Font);
        return new Size(text.Width + Padding.Horizontal, Math.Max((int)Math.Round(32 * ScaleFactor), text.Height + Padding.Vertical));
    }

    private bool CanAnimateHover => !IsDisposed && !Disposing && Enabled && Visible;

    protected override void OnMouseEnter(EventArgs e)
    {
        // The native event invokes application handlers synchronously. A
        // handler may hide, disable, dispose or reverse this hover.
        hot = true;
        base.OnMouseEnter(e);
        if (hot && CanAnimateHover) hover.SpringTo(1f, OpsisTokens.DurationFast);
    }
    protected override void OnMouseLeave(EventArgs e)
    {
        hot = false;
        base.OnMouseLeave(e);
        if (!hot && CanAnimateHover) hover.SpringTo(0f, OpsisTokens.DurationFast);
    }
    protected override void OnEnabledChanged(EventArgs e)
    {
        base.OnEnabledChanged(e);
        if (IsDisposed || Disposing) return;
        if (!Enabled) { hot = false; hover.Snap(0); }
        Invalidate();
    }
    protected override void OnVisibleChanged(EventArgs e)
    {
        base.OnVisibleChanged(e);
        if (!IsDisposed && !Disposing && !Visible) { hot = false; hover.Snap(0); }
    }
    protected override void OnHandleDestroyed(EventArgs e)
    {
        hot = false;
        // Handle recreation must not keep the previous hover colour.
        hover.Snap(0);
        base.OnHandleDestroyed(e);
    }
    protected override void OnGotFocus(EventArgs e) { base.OnGotFocus(e); Invalidate(); }
    protected override void OnLostFocus(EventArgs e) { base.OnLostFocus(e); Invalidate(); }

    protected override void Dispose(bool disposing)
    {
        if (disposing) { hot = false; hover.Stop(); }
        base.Dispose(disposing);
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        var t = OpsisTheme.Current;
        var g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        FlatDraw.ClearBackdrop(g, this);

        if (Width <= 1 || Height <= 1) return;
        var rect = new Rectangle(0, 0, Width - 1, Height - 1);
        using var path = FlatDraw.Rounded(rect, Math.Min(Height / 2, FlatDraw.Radius(Height / 2, ScaleFactor)));
        var filled = kind != ButtonKind.Secondary;
        var highContrast = OpsisTokens.HighContrast;
        var h = highContrast ? 0f : HoverAmount;
        var baseFill = kind == ButtonKind.Danger ? OpsisTokens.Danger(t) : t.Accent;
        var fill = filled ? FlatDraw.Blend(baseFill, Color.White, 0.15 * h) : FlatDraw.Blend(t.Surface, FlatDraw.SurfaceHover, h);
        if (highContrast)
            fill = Enabled && filled ? SystemColors.Highlight : SystemColors.Window;
        else if (!Enabled) fill = t.Surface;
        if (Enabled && !filled && !highContrast) FlatDraw.FillSurface(g, path, rect, fill);
        else { using var brush = new SolidBrush(fill); g.FillPath(brush, path); }
        if (!filled || highContrast)
        {
            var outline = highContrast ? (Enabled ? SystemColors.WindowText : SystemColors.GrayText)
                : Enabled ? FlatDraw.Blend(t.Border, t.Accent, h) : t.Border;
            using var pen = new Pen(outline);
            g.DrawPath(pen, path);
        }
        if (Enabled) FlatDraw.GlassRim(g, path, rect);
        var color = !Enabled ? t.TextMuted : filled
            ? FlatDraw.ReadableForeground(kind == ButtonKind.Danger ? OpsisTokens.OnStatus(baseFill) : t.OnAccent, fill)
            : FlatDraw.ReadableForeground(t.Text, fill);
        if (highContrast)
            color = !Enabled ? SystemColors.GrayText : filled ? SystemColors.HighlightText : SystemColors.WindowText;
        var flags = TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine | TextFormatFlags.EndEllipsis;
        if (RightToLeft == RightToLeft.Yes) flags |= TextFormatFlags.RightToLeft;
        TextRenderer.DrawText(g, Text, Font, rect, color, flags);
        if (Focused && ShowFocusCues)
            FlatDraw.FocusRing(g, rect, Height / 2, FlatDraw.ReadableForeground(highContrast ? color : t.Accent, fill, 3), Math.Max(2f, 2f * ScaleFactor));
    }
}
