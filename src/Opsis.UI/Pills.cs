using System.Drawing.Drawing2D;

namespace Opsis.UI;

public enum BadgeKind { Neutral, Accent, Success, Warning, Danger }

/// <summary>
/// Chip / status pill (GearWin HealthCheckPillStyle: 1.5 px border, radius 14, padding 12,7, 12 pt semibold). The text always carries the meaning;
/// the colour only supports it (so colour-blind users and High Contrast lose nothing). <see cref="Active"/> fills the pill (a running scan).
/// </summary>
public class Badge : Control, IScaledControl
{
    private BadgeKind kind;
    private bool active;

    public Badge()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
        SetStyle(ControlStyles.Selectable, false);
        TabStop = false;
        Font = new Font("Segoe UI", OpsisTokens.FontSub * 0.75f, FontStyle.Bold); // 12 px = 9 pt
        AutoSize = true;
        Margin = new Padding(0, 3, 6, 3);
        OpsisLive.Bind(this, Invalidate, language: false, runNow: false);
    }

    public virtual float ScaleFactor => DeviceDpi / 96f;

    public BadgeKind Kind { get => kind; set { kind = value; Invalidate(); } }

    /// <summary>True = filled with the kind colour.</summary>
    public bool Active { get => active; set { active = value; Invalidate(); } }

    public override string Text { get => base.Text; set { base.Text = value; if (AutoSize) Size = GetPreferredSize(Size.Empty); Invalidate(); } }

    public override Size GetPreferredSize(Size proposedSize)
    {
        var text = TextRenderer.MeasureText(Text, Font, Size.Empty, TextFormatFlags.NoPadding | TextFormatFlags.SingleLine);
        var s = ScaleFactor;
        return new Size(text.Width + OpsisTokens.Px(24, s), text.Height + OpsisTokens.Px(14, s));
    }

    public Color KindColor(IOpsisTheme t) => kind switch
    {
        BadgeKind.Accent => t.Accent,
        BadgeKind.Success => OpsisTokens.Success(t),
        BadgeKind.Warning => OpsisTokens.Warning(t),
        BadgeKind.Danger => OpsisTokens.Danger(t),
        _ => t.Border
    };

    protected override void OnPaint(PaintEventArgs e)
    {
        var t = OpsisTheme.Current;
        var g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        FlatDraw.ClearBackdrop(g, this);
        var s = ScaleFactor;
        var rect = new Rectangle(0, 0, Width - 1, Height - 1);
        var c = KindColor(t);
        using var path = FlatDraw.Rounded(rect, Math.Min(Height / 2, OpsisTokens.Px(OpsisTokens.RadiusPill, s)));
        var fillColor = active ? c : t.Surface;
        using (var b = new SolidBrush(fillColor)) g.FillPath(b, path);
        using (var pen = new Pen(c, Math.Max(1f, 1.5f * s))) g.DrawPath(pen, path);
        var text = active ? (kind == BadgeKind.Neutral ? t.Text : OpsisTokens.OnStatus(c)) : t.Text;
        var flags = TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine | TextFormatFlags.NoPadding;
        if (RightToLeft == RightToLeft.Yes) flags |= TextFormatFlags.RightToLeft;
        TextRenderer.DrawText(g, Text, Font, rect, text, flags);
    }
}

/// <summary>The attention dot of GearWin (PulsingIconContainerStyle): opacity 1 -> 0.25 and scale 1 -> 1.35 over 800 ms, back and forth. Still (full opacity) with reduce motion.</summary>
public class PulsingDot : Control, IScaledControl
{
    private readonly Tween pulse = new();
    private Color? tint;

    public PulsingDot()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
        SetStyle(ControlStyles.Selectable, false);
        TabStop = false;
        Size = new Size(16, 16);
        pulse.Changed = Invalidate;
    }

    public virtual float ScaleFactor => DeviceDpi / 96f;

    public Color? Tint { get => tint; set { tint = value; Invalidate(); } }

    /// <summary>0..1 animation phase.</summary>
    public float Phase => pulse.Value;

    public bool Pulsing => pulse.Running;

    public static float OpacityOf(float phase) => 1f - 0.75f * phase;

    public static float ScaleOf(float phase) => 1f + 0.35f * phase;

    /// <summary>Starts / stops the pulse. With reduce motion nothing moves.</summary>
    public void SetPulsing(bool on) { if (on) pulse.Loop(OpsisTokens.DurationPulse, true, 0f); else pulse.Snap(0f); }

    protected override void Dispose(bool disposing) { if (disposing) pulse.Stop(); base.Dispose(disposing); }

    protected override void OnPaint(PaintEventArgs e)
    {
        var g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        FlatDraw.ClearBackdrop(g, this);
        var color = tint ?? OpsisTokens.Warning(OpsisTheme.Current);
        var baseD = Math.Min(Width, Height) / 1.35f - 2;
        var d = baseD * ScaleOf(pulse.Value);
        var a = (int)(255 * OpacityOf(pulse.Value));
        using var b = new SolidBrush(Color.FromArgb(a, color));
        g.FillEllipse(b, (Width - d) / 2, (Height - d) / 2, d, d);
    }
}

/// <summary>Progress bar: rounded track + accent fill; <see cref="Indeterminate"/> shows a sliding segment (still, one third filled, with reduce motion).</summary>
public class FlatProgress : Control, IScaledControl
{
    private readonly Tween marquee = new();
    private int value;
    private bool indeterminate;

    public FlatProgress()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
        SetStyle(ControlStyles.Selectable, false);
        TabStop = false;
        Size = new Size(200, 8);
        marquee.Changed = Invalidate;
        OpsisLive.Bind(this, Invalidate, language: false, runNow: false);
    }

    public virtual float ScaleFactor => DeviceDpi / 96f;

    /// <summary>0..100.</summary>
    public int Value { get => value; set { var v = Math.Clamp(value, 0, 100); if (v == this.value) return; this.value = v; Invalidate(); AccessibilityNotifyClients(AccessibleEvents.ValueChange, -1); } }

    protected override AccessibleObject CreateAccessibilityInstance() => new Accessibility.ValueObject(this, AccessibleRole.ProgressBar,
        () => Indeterminate ? "" : Value + "%");

    public bool Indeterminate
    {
        get => indeterminate;
        set
        {
            if (indeterminate == value) return;
            indeterminate = value;
            if (value) marquee.Loop(OpsisTokens.DurationMarquee, false, 0f); else marquee.Snap(0f);
            Invalidate();
        }
    }

    /// <summary>Fill rectangle (without the track) for the current state; width of the marquee segment is a third of the track.</summary>
    public Rectangle FillBounds()
    {
        var w = Width;
        if (!indeterminate) return new Rectangle(0, 0, (int)Math.Round(w * value / 100.0), Height);
        var seg = w / 3;
        if (!OpsisMotion.Enabled) return new Rectangle(0, 0, seg, Height);
        var x = (int)Math.Round(-seg + (w + seg) * marquee.Value);
        var left = Math.Max(0, x);
        var right = Math.Min(w, x + seg);
        return new Rectangle(left, 0, Math.Max(0, right - left), Height);
    }

    protected override void Dispose(bool disposing) { if (disposing) marquee.Stop(); base.Dispose(disposing); }

    protected override void OnPaint(PaintEventArgs e)
    {
        var t = OpsisTheme.Current;
        var g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        FlatDraw.ClearBackdrop(g, this);
        var track = new Rectangle(0, 0, Width - 1, Height - 1);
        using var tp = FlatDraw.Rounded(track, track.Height / 2);
        using (var b = new SolidBrush(OpsisTokens.HighContrast ? t.Background : t.Border)) g.FillPath(b, tp);
        if (OpsisTokens.HighContrast) { using var pen = new Pen(t.Text); g.DrawPath(pen, tp); }
        var fill = FillBounds();
        if (fill.Width <= 0) return;
        fill.Width = Math.Min(fill.Width, track.Width);
        var clip = g.Save();
        g.SetClip(tp, CombineMode.Intersect);
        using var fp = FlatDraw.Rounded(new Rectangle(fill.X, 0, Math.Max(fill.Width, track.Height), track.Height), track.Height / 2);
        using (var b = new SolidBrush(t.Accent)) g.FillPath(b, fp);
        g.Restore(clip);
    }
}

public enum PillStyle { Tab, Chip, Rail }

/// <summary>
/// The GearWin pill navigation in one control: <see cref="PillStyle.Tab"/> (horizontal strip, selected = TabSelect surface), <see cref="PillStyle.Chip"/>
/// (sub-page chips, selected = accent fill) and <see cref="PillStyle.Rail"/> (vertical rail, selected = surface + 3 px accent bar). Hover fades in 150 ms,
/// arrow keys / Home / End move the selection, the focused item shows the 2 px accent ring, RTL mirrors the strip.
/// </summary>
public class PillNav : Control, IScaledControl
{
    private readonly List<string> items = new();
    private Rectangle[] rects = Array.Empty<Rectangle>();
    private readonly Tween hoverFade = new();
    private int selected = -1, hoverIndex = -1, fadeIndex = -1;
    private PillStyle style;

    public PillNav()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw | ControlStyles.Selectable, true);
        TabStop = true;
        Font = new Font("Segoe UI", OpsisTokens.FontBody * 0.75f, FontStyle.Bold);
        Cursor = Cursors.Hand;
        Height = 40;
        hoverFade.Changed = Invalidate;
        OpsisLive.Bind(this, Invalidate, language: false, runNow: false);
    }

    public virtual float ScaleFactor => DeviceDpi / 96f;

    public event EventHandler? SelectedIndexChanged;

    public PillStyle Style { get => style; set { style = value; Relayout(); } }

    public IReadOnlyList<string> Items => items;

    public int SelectedIndex
    {
        get => selected;
        set
        {
            var v = items.Count == 0 ? -1 : Math.Clamp(value, 0, items.Count - 1);
            if (v == selected) return;
            selected = v;
            Invalidate();
            AccessibilityNotifyClients(AccessibleEvents.Selection, v);
            SelectedIndexChanged?.Invoke(this, EventArgs.Empty);
        }
    }

    public void SetItems(IEnumerable<string> texts, int select = 0)
    {
        items.Clear(); items.AddRange(texts);
        selected = items.Count == 0 ? -1 : Math.Clamp(select, 0, items.Count - 1);
        Relayout();
    }

    public Rectangle ItemBounds(int i) => i >= 0 && i < rects.Length ? rects[i] : Rectangle.Empty;

    protected override AccessibleObject CreateAccessibilityInstance() => new Accessibility.ItemsObject(this, AccessibleRole.PageTabList, AccessibleRole.PageTab,
        () => items, () => selected, i => SelectedIndex = i, ItemBounds);

    /// <summary>The padding of one item in 96-DPI pixels (GearWin: 18,9 tab; 14,6 chip; 18,10 rail).</summary>
    public static Size ItemPadding(PillStyle s) => s switch { PillStyle.Chip => new Size(14, 6), PillStyle.Rail => new Size(18, 10), _ => new Size(18, 9) };

    private bool Vertical => style == PillStyle.Rail;

    private void Relayout()
    {
        var s = ScaleFactor;
        var pad = ItemPadding(style);
        var gap = OpsisTokens.Px(style == PillStyle.Rail ? 4 : 3, s);
        rects = new Rectangle[items.Count];
        var x = 0; var y = 0;
        var rtl = RightToLeft == RightToLeft.Yes && !Vertical;
        for (var i = 0; i < items.Count; i++)
        {
            var sz = TextRenderer.MeasureText(items[i], Font, Size.Empty, TextFormatFlags.NoPadding | TextFormatFlags.SingleLine);
            var h = sz.Height + OpsisTokens.Px(pad.Height, s) * 2;
            if (Vertical) { rects[i] = new Rectangle(0, y, Math.Max(1, Width - 1), h); y += h + gap; }
            else
            {
                var w = sz.Width + OpsisTokens.Px(pad.Width, s) * 2;
                rects[i] = new Rectangle(x, 0, w, h);
                x += w + gap;
            }
        }
        if (rtl) for (var i = 0; i < rects.Length; i++) rects[i].X = Width - 1 - rects[i].Right;
        if (!Vertical && rects.Length > 0) Height = rects.Max(r => r.Bottom) + 1;
        Invalidate();
    }

    protected override void OnResize(EventArgs e) { base.OnResize(e); Relayout(); }
    protected override void OnRightToLeftChanged(EventArgs e) { base.OnRightToLeftChanged(e); Relayout(); }
    protected override void OnFontChanged(EventArgs e) { base.OnFontChanged(e); Relayout(); }
    protected override void OnDpiChangedAfterParent(EventArgs e) { base.OnDpiChangedAfterParent(e); Relayout(); }

    private int HitTest(Point p) { for (var i = 0; i < rects.Length; i++) if (rects[i].Contains(p)) return i; return -1; }

    protected override void OnMouseMove(MouseEventArgs e)
    {
        base.OnMouseMove(e);
        var i = HitTest(e.Location);
        if (i == hoverIndex) return;
        hoverIndex = i;
        if (i >= 0) { fadeIndex = i; hoverFade.Snap(0f); hoverFade.To(1f, OpsisTokens.DurationHover); }
        else hoverFade.To(0f, OpsisTokens.DurationHover);
    }

    protected override void OnMouseLeave(EventArgs e) { base.OnMouseLeave(e); hoverIndex = -1; hoverFade.To(0f, OpsisTokens.DurationHover); }

    protected override void OnMouseDown(MouseEventArgs e)
    {
        base.OnMouseDown(e);
        var i = HitTest(e.Location);
        if (i >= 0) { Focus(); SelectedIndex = i; }
    }

    protected override bool IsInputKey(Keys keyData) => keyData is Keys.Left or Keys.Right or Keys.Up or Keys.Down or Keys.Home or Keys.End || base.IsInputKey(keyData);

    protected override void OnKeyDown(KeyEventArgs e)
    {
        base.OnKeyDown(e);
        if (items.Count == 0) return;
        var rtl = RightToLeft == RightToLeft.Yes && !Vertical;
        var next = e.KeyCode switch
        {
            Keys.Right => selected + (rtl ? -1 : 1),
            Keys.Left => selected + (rtl ? 1 : -1),
            Keys.Down => selected + 1,
            Keys.Up => selected - 1,
            Keys.Home => 0,
            Keys.End => items.Count - 1,
            _ => selected
        };
        if (next != selected) { SelectedIndex = next; e.Handled = true; }
    }

    protected override void OnGotFocus(EventArgs e) { base.OnGotFocus(e); Invalidate(); }
    protected override void OnLostFocus(EventArgs e) { base.OnLostFocus(e); Invalidate(); }
    protected override void Dispose(bool disposing) { if (disposing) hoverFade.Stop(); base.Dispose(disposing); }

    protected override void OnPaint(PaintEventArgs e)
    {
        var t = OpsisTheme.Current;
        var g = e.Graphics;
        var s = ScaleFactor;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        FlatDraw.ClearBackdrop(g, this);
        var radius = FlatDraw.Radius(OpsisTokens.Px(OpsisTokens.RadiusControl, s), s);
        var tabSelect = FlatDraw.Blend(t.Surface, t.Accent, t.IsDark ? 0.18 : 0.12);
        var hc = OpsisTokens.HighContrast;
        for (var i = 0; i < rects.Length; i++)
        {
            var r = rects[i];
            var isSel = i == selected;
            var hoverAmount = i == fadeIndex ? hoverFade.Value : 0f;
            Color back;
            if (style == PillStyle.Chip) back = isSel ? t.Accent : FlatDraw.Blend(t.Surface, FlatDraw.SurfaceHover, hoverAmount);
            else back = isSel ? tabSelect : FlatDraw.Blend(t.Background, FlatDraw.SurfaceHover, hoverAmount);
            if (hc && isSel) back = t.Text;
            using (var path = FlatDraw.Rounded(r, radius))
            using (var b = new SolidBrush(back)) g.FillPath(b, path);
            var fore = hc && isSel ? t.Background : style == PillStyle.Chip && isSel ? t.OnAccent : isSel ? t.Text : style == PillStyle.Chip ? t.Text : t.TextMuted;
            var flags = TextFormatFlags.VerticalCenter | TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine | TextFormatFlags.NoPadding;
            var textRect = r;
            if (Vertical)
            {
                textRect.X += OpsisTokens.Px(ItemPadding(style).Width, s);
                flags |= TextFormatFlags.Left;
            }
            else flags |= TextFormatFlags.HorizontalCenter;
            if (RightToLeft == RightToLeft.Yes) flags |= TextFormatFlags.RightToLeft;
            TextRenderer.DrawText(g, items[i], Font, textRect, fore, flags);
            if (Vertical && isSel)
            {
                var bw = OpsisTokens.Px(3, s); var bh = OpsisTokens.Px(16, s);
                var bx = RightToLeft == RightToLeft.Yes ? r.Right - OpsisTokens.Px(1, s) - bw : r.X + OpsisTokens.Px(1, s);
                using var bar = FlatDraw.Rounded(new Rectangle(bx, r.Y + (r.Height - bh) / 2, bw, bh), OpsisTokens.RadiusBar);
                using var bb = new SolidBrush(t.Accent);
                g.FillPath(bb, bar);
            }
            // keyboard focus: the selected item carries it (a roving focus, like the GearWin pills)
            if (isSel && Focused && ShowFocusCues) FlatDraw.FocusRing(g, r, radius);
        }
    }
}
