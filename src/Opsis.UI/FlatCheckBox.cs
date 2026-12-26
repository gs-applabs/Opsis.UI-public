using System.Drawing.Drawing2D;

namespace Opsis.UI;

/// <summary>
/// Rounded check box with an accent-filled tick. Paints on its parent's BackColor, supports <c>CheckState.Indeterminate</c> (set <c>ThreeState</c>),
/// shows a focus ring for keyboard focus, scales with the monitor DPI, mirrors for right-to-left and toggles with Space (the standard CheckBox behaviour).
/// </summary>
public class FlatCheckBox : CheckBox, IScaledControl
{
    private const int BaseBox = 18;
    private const int BaseGap = 10;
    private bool hot;

    public FlatCheckBox()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.Selectable, true);
        TabStop = true;
        Font = new Font("Segoe UI", 9.5f);
        AutoSize = false;
        Cursor = Cursors.Hand;
        Margin = new Padding(0, 4, 0, 4);
    }

    public virtual float ScaleFactor => DeviceDpi / 96f;

    private int BoxSize => (int)Math.Round(BaseBox * ScaleFactor);
    private int Gap => (int)Math.Round(BaseGap * ScaleFactor);

    // Room around the box for the focus ring and the half-stroke of the outline: without it the box was clipped at the control's left/top edge
    // (a cut corner) and the ring was cut off.
    private int Inset => Math.Max(3, (int)Math.Round(3 * ScaleFactor));

    public override Size GetPreferredSize(Size proposedSize)
    {
        var box = BoxSize;
        var inset = Inset;
        if (string.IsNullOrEmpty(Text)) return new Size(box + 2 * inset, box + 2 * inset);
        var text = TextRenderer.MeasureText(Text, Font);
        return new Size(inset + box + Gap + text.Width, Math.Max(box + 2 * inset, text.Height + 4));
    }

    protected override void OnTextChanged(EventArgs e) { base.OnTextChanged(e); Size = GetPreferredSize(Size.Empty); }
    protected override void OnCreateControl() { base.OnCreateControl(); Size = GetPreferredSize(Size.Empty); }
    protected override void OnDpiChangedAfterParent(EventArgs e) { base.OnDpiChangedAfterParent(e); Size = GetPreferredSize(Size.Empty); }
    protected override void OnMouseEnter(EventArgs e) { base.OnMouseEnter(e); hot = true; Invalidate(); }
    protected override void OnMouseLeave(EventArgs e) { base.OnMouseLeave(e); hot = false; Invalidate(); }
    protected override void OnGotFocus(EventArgs e) { base.OnGotFocus(e); Invalidate(); }
    protected override void OnLostFocus(EventArgs e) { base.OnLostFocus(e); Invalidate(); }
    protected override void OnEnabledChanged(EventArgs e) { base.OnEnabledChanged(e); Invalidate(); }

    /// <summary>The rectangle of the box itself (at the right edge in right-to-left layouts).</summary>
    public Rectangle BoxBounds
    {
        get
        {
            var size = BoxSize;
            var x = RightToLeft == RightToLeft.Yes ? Width - size - Inset : Inset;
            return new Rectangle(x, (Height - size) / 2, size, size);
        }
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        var t = OpsisTheme.Current;
        var g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        var highContrast = OpsisTokens.HighContrast;
        if (highContrast) g.Clear(SystemColors.Window);
        else FlatDraw.ClearBackdrop(g, this);
        var foreground = highContrast
            ? (Enabled ? SystemColors.WindowText : SystemColors.GrayText)
            : (Enabled ? t.Text : t.TextMuted);

        var box = BoxBounds;
        var size = box.Width;
        var focusPad = Math.Max(2, (int)Math.Round(3 * ScaleFactor));
        if (Focused && ShowFocusCues)
            FlatDraw.FocusRing(g, Rectangle.Inflate(box, focusPad, focusPad),
                (int)Math.Round(7 * ScaleFactor), highContrast ? foreground : t.Accent,
                Math.Max(2f, 2f * ScaleFactor));
        using var path = FlatDraw.Rounded(box, FlatDraw.Radius((int)Math.Round(5 * ScaleFactor), ScaleFactor / 2f));
        var stroke = Math.Max(1.5f, 1.5f * ScaleFactor);
        if (CheckState != CheckState.Unchecked)
        {
            var selectedFill = highContrast
                ? (Enabled ? SystemColors.Highlight : SystemColors.GrayText)
                : (Enabled ? t.Accent : t.TextMuted);
            var mark = highContrast
                ? (Enabled ? SystemColors.HighlightText : SystemColors.Window)
                : FlatDraw.ReadableForeground(t.OnAccent, selectedFill);
            using var fill = new SolidBrush(selectedFill);
            g.FillPath(fill, path);
            using var tick = new Pen(mark, Math.Max(2f, 2f * ScaleFactor)) { StartCap = LineCap.Round, EndCap = LineCap.Round, LineJoin = LineJoin.Round };
            if (CheckState == CheckState.Indeterminate)
                g.DrawLine(tick, box.X + size * 0.26f, box.Y + size * 0.5f, box.X + size * 0.74f, box.Y + size * 0.5f);
            else
                g.DrawLines(tick, new[]
                {
                    new PointF(box.X + size * 0.22f, box.Y + size * 0.52f),
                    new PointF(box.X + size * 0.42f, box.Y + size * 0.74f),
                    new PointF(box.X + size * 0.80f, box.Y + size * 0.28f)
                });
        }
        else
        {
            using var fill = new SolidBrush(highContrast ? SystemColors.Window : t.Background);
            g.FillPath(fill, path);
            using var pen = new Pen(highContrast ? foreground : (hot && Enabled ? t.Accent : t.TextMuted), stroke);
            g.DrawPath(pen, path);
        }

        if (!string.IsNullOrEmpty(Text))
        {
            var rtl = RightToLeft == RightToLeft.Yes;
            var used = size + Gap + Inset;
            var textRect = rtl ? new Rectangle(0, 0, Math.Max(0, Width - used), Height) : new Rectangle(used, 0, Math.Max(0, Width - used), Height);
            var flags = TextFormatFlags.VerticalCenter | TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine | TextFormatFlags.EndEllipsis;
            if (rtl) flags |= TextFormatFlags.RightToLeft | TextFormatFlags.Right;
            if (textRect.Width > 0 && textRect.Height > 0)
                TextRenderer.DrawText(g, Text, Font, textRect, foreground, flags);
        }
    }
}
