using System.Drawing.Drawing2D;

namespace Opsis.UI;

/// <summary>
/// Thin scroll bar (GearWin ScrollBar style): 12 px wide, transparent track, a rounded 4 px thumb with 3 px margin in the border colour (stronger on hover / drag).
/// Vertical or horizontal; mouse wheel, drag, click in the track pages. The thumb maths is public static so it is testable without a screen.
/// </summary>
public class FlatScrollBar : Control, IScaledControl
{
    private int minimum, maximum = 100, largeChange = 10, value;
    private bool vertical = true, hotThumb, dragging;
    private int dragOffset;

    public FlatScrollBar()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
        SetStyle(ControlStyles.Selectable, false);
        TabStop = false;
        Width = OpsisTokens.ScrollBarThickness;
        Height = 100;
    }

    public virtual float ScaleFactor => DeviceDpi / 96f;

    public event EventHandler? ValueChanged;

    public int Minimum { get => minimum; set { minimum = value; Invalidate(); } }
    public int Maximum { get => maximum; set { maximum = Math.Max(value, minimum); Value = this.value; Invalidate(); } }
    public int LargeChange { get => largeChange; set { largeChange = Math.Max(1, value); Invalidate(); } }

    public bool Vertical { get => vertical; set { vertical = value; Invalidate(); } }

    public int Value
    {
        get => value;
        set
        {
            var v = Math.Clamp(value, minimum, Math.Max(minimum, maximum - largeChange));
            if (v == this.value) return;
            this.value = v; Invalidate(); AccessibilityNotifyClients(AccessibleEvents.ValueChange, -1); ValueChanged?.Invoke(this, EventArgs.Empty);
        }
    }

    public bool CanScroll => maximum - minimum > largeChange;

    protected override AccessibleObject CreateAccessibilityInstance() => new Accessibility.ValueObject(this, AccessibleRole.ScrollBar,
        () => Value.ToString(System.Globalization.CultureInfo.CurrentCulture),
        text => { if (int.TryParse(text, out var v)) Value = v; });

    /// <summary>The thumb rectangle inside a track of <paramref name="track"/> pixels (length along the bar), as (offset, length). Minimum length 24 px at 100 %.</summary>
    public static (int Offset, int Length) ThumbSpan(int track, int minimum, int maximum, int largeChange, int value, int minLength)
    {
        var range = Math.Max(1, maximum - minimum);
        var len = Math.Clamp((int)Math.Round(track * (double)Math.Min(largeChange, range) / range), Math.Min(minLength, track), track);
        var free = track - len;
        var scrollable = Math.Max(1, range - largeChange);
        var off = (int)Math.Round(free * (double)(value - minimum) / scrollable);
        return (Math.Clamp(off, 0, free), len);
    }

    /// <summary>The value for a thumb offset (inverse of <see cref="ThumbSpan"/>).</summary>
    public static int ValueAt(int track, int minimum, int maximum, int largeChange, int offset, int minLength)
    {
        var (_, len) = ThumbSpan(track, minimum, maximum, largeChange, minimum, minLength);
        var free = Math.Max(1, track - len);
        return minimum + (int)Math.Round((double)Math.Clamp(offset, 0, free) / free * Math.Max(0, maximum - minimum - largeChange));
    }

    public Rectangle ThumbBounds
    {
        get
        {
            var track = vertical ? Height : Width;
            var (off, len) = ThumbSpan(track, minimum, maximum, largeChange, value, OpsisTokens.Px(24, ScaleFactor));
            return vertical ? new Rectangle(0, off, Width, len) : new Rectangle(off, 0, len, Height);
        }
    }

    protected override void OnMouseMove(MouseEventArgs e)
    {
        base.OnMouseMove(e);
        if (dragging)
        {
            var track = vertical ? Height : Width;
            var pos = vertical ? e.Y : e.X;
            Value = ValueAt(track, minimum, maximum, largeChange, pos - dragOffset, OpsisTokens.Px(24, ScaleFactor));
            return;
        }
        var hot = ThumbBounds.Contains(e.Location);
        if (hot != hotThumb) { hotThumb = hot; Invalidate(); }
    }

    protected override void OnMouseLeave(EventArgs e) { base.OnMouseLeave(e); if (!dragging && hotThumb) { hotThumb = false; Invalidate(); } }

    protected override void OnMouseDown(MouseEventArgs e)
    {
        base.OnMouseDown(e);
        if (!CanScroll) return;
        var thumb = ThumbBounds;
        if (thumb.Contains(e.Location)) { dragging = true; Capture = true; dragOffset = (vertical ? e.Y - thumb.Y : e.X - thumb.X); }
        else
        {
            var before = vertical ? e.Y < thumb.Y : e.X < thumb.X;
            Value += before ? -largeChange : largeChange;
        }
    }

    protected override void OnMouseUp(MouseEventArgs e) { base.OnMouseUp(e); dragging = false; Capture = false; Invalidate(); }

    protected override void OnMouseWheel(MouseEventArgs e) { base.OnMouseWheel(e); Value -= Math.Sign(e.Delta) * Math.Max(1, largeChange / 3); }

    protected override void OnPaint(PaintEventArgs e)
    {
        var g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        FlatDraw.ClearBackdrop(g, this);
        if (!CanScroll) return;
        var m = OpsisTokens.Px(3, ScaleFactor);
        var thumb = Rectangle.Inflate(ThumbBounds, vertical ? -m : 0, vertical ? 0 : -m);
        if (thumb.Width < 2 || thumb.Height < 2) return;
        using var path = FlatDraw.Rounded(thumb, Math.Min(OpsisTokens.Px(OpsisTokens.RadiusSmall, ScaleFactor), Math.Min(thumb.Width, thumb.Height) / 2));
        using var b = new SolidBrush(OpsisTokens.ScrollThumb(OpsisTheme.Current, hotThumb || dragging));
        g.FillPath(b, path);
    }
}

/// <summary>
/// Owner-drawn list (GearWin ListBoxItem style): rows of 32 px, hover fill, and for the selected row a surface fill + 4 px accent bar on the start side + a check mark
/// at the end + bold text (three independent cues, so a selection is visible in every theme and in High Contrast). Keyboard: Up/Down/Home/End/PageUp/PageDown.
/// Scrolls with the wheel and the themed <see cref="FlatScrollBar"/>. Only the visible rows are painted (virtual).
/// </summary>
public class FlatList : Control, IScaledControl
{
    private readonly List<string> items = new();
    private readonly FlatScrollBar bar = new() { Visible = false };
    private int selected = -1, hover = -1, top;
    private Font? bold;

    public FlatList()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw | ControlStyles.Selectable, true);
        TabStop = true;
        Font = new Font("Segoe UI", OpsisTokens.FontBody * 0.75f);
        Size = new Size(240, 160);
        Controls.Add(bar);
        bar.ValueChanged += (_, _) => { top = bar.Value; Invalidate(); };
        OpsisLive.Bind(this, Invalidate, language: false, runNow: false);
    }

    public virtual float ScaleFactor => DeviceDpi / 96f;

    public event EventHandler? SelectedIndexChanged;

    public int RowHeight => OpsisTokens.Px(OpsisTokens.RowHeight, ScaleFactor);

    public IReadOnlyList<string> Items => items;

    public int SelectedIndex
    {
        get => selected;
        set
        {
            var v = items.Count == 0 ? -1 : Math.Clamp(value, -1, items.Count - 1);
            if (v == selected) return;
            selected = v;
            EnsureVisible(v);
            Invalidate();
            AccessibilityNotifyClients(AccessibleEvents.Selection, v);
            SelectedIndexChanged?.Invoke(this, EventArgs.Empty);
        }
    }

    public void SetItems(IEnumerable<string> texts, int select = -1)
    {
        items.Clear(); items.AddRange(texts);
        selected = select < items.Count ? select : -1;
        top = 0;
        UpdateBar();
        Invalidate();
    }

    public int VisibleRows => Math.Max(1, Height / RowHeight);

    protected override AccessibleObject CreateAccessibilityInstance() => new Accessibility.ItemsObject(this, AccessibleRole.List, AccessibleRole.ListItem,
        () => items, () => selected, i => SelectedIndex = i,
        i => i >= top && i < top + VisibleRows ? new Rectangle(0, (i - top) * RowHeight, Width, RowHeight) : Rectangle.Empty);

    public bool NeedsScroll => items.Count > VisibleRows;

    public int TopIndex => top;

    private void UpdateBar()
    {
        var need = NeedsScroll;
        bar.Visible = need;
        if (!need) { top = 0; return; }
        bar.Left = RightToLeft == RightToLeft.Yes ? 0 : Width - bar.Width;
        bar.Top = 0; bar.Height = Height;
        bar.Minimum = 0; bar.Maximum = items.Count; bar.LargeChange = VisibleRows;
        bar.Value = top;
    }

    private void EnsureVisible(int i)
    {
        if (i < 0) return;
        if (i < top) top = i;
        else if (i >= top + VisibleRows) top = i - VisibleRows + 1;
        if (bar.Visible) bar.Value = top;
    }

    protected override void OnResize(EventArgs e) { base.OnResize(e); UpdateBar(); }

    private int HitTest(Point p) { var i = top + p.Y / Math.Max(1, RowHeight); return i >= 0 && i < items.Count ? i : -1; }

    protected override void OnMouseMove(MouseEventArgs e) { base.OnMouseMove(e); var i = HitTest(e.Location); if (i != hover) { hover = i; Invalidate(); } }
    protected override void OnMouseLeave(EventArgs e) { base.OnMouseLeave(e); hover = -1; Invalidate(); }
    protected override void OnMouseDown(MouseEventArgs e) { base.OnMouseDown(e); Focus(); var i = HitTest(e.Location); if (i >= 0) SelectedIndex = i; }

    protected override void OnMouseWheel(MouseEventArgs e)
    {
        base.OnMouseWheel(e);
        if (!bar.Visible) return;
        bar.Value -= Math.Sign(e.Delta) * 3;
    }

    protected override bool IsInputKey(Keys keyData) => keyData is Keys.Up or Keys.Down or Keys.Home or Keys.End or Keys.PageUp or Keys.PageDown || base.IsInputKey(keyData);

    protected override void OnKeyDown(KeyEventArgs e)
    {
        base.OnKeyDown(e);
        if (items.Count == 0) return;
        var from = Math.Max(0, selected);
        var next = e.KeyCode switch
        {
            Keys.Down => selected + 1,
            Keys.Up => from - 1,
            Keys.Home => 0,
            Keys.End => items.Count - 1,
            Keys.PageDown => from + VisibleRows,
            Keys.PageUp => from - VisibleRows,
            _ => selected
        };
        if (next != selected) { SelectedIndex = next; e.Handled = true; }
    }

    protected override void OnGotFocus(EventArgs e) { base.OnGotFocus(e); Invalidate(); }
    protected override void OnLostFocus(EventArgs e) { base.OnLostFocus(e); Invalidate(); }

    protected override void OnPaint(PaintEventArgs e)
    {
        var t = OpsisTheme.Current;
        var g = e.Graphics;
        var s = ScaleFactor;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        FlatDraw.ClearBackdrop(g, this);
        var rtl = RightToLeft == RightToLeft.Yes;
        var rowH = RowHeight;
        var width = Width - (bar.Visible ? bar.Width : 0);
        var radius = FlatDraw.Radius(OpsisTokens.Px(OpsisTokens.RadiusControl, s), s);
        bold ??= new Font(Font, FontStyle.Bold);
        var first = top;
        var last = Math.Min(items.Count, top + VisibleRows + 1);
        for (var i = first; i < last; i++)
        {
            var r = new Rectangle(rtl && bar.Visible ? bar.Width : 0, (i - top) * rowH, width - 1, rowH - 2);
            var isSel = i == selected;
            if (isSel || i == hover)
            {
                using var path = FlatDraw.Rounded(r, radius);
                using var b = new SolidBrush(isSel ? FlatDraw.Blend(t.Surface, t.Accent, t.IsDark ? 0.18 : 0.12) : FlatDraw.SurfaceHover);
                g.FillPath(b, path);
            }
            var pad = OpsisTokens.Px(OpsisTokens.SpaceM, s);
            var textRect = Rectangle.Inflate(r, -pad, 0);
            if (isSel)
            {
                var bw = OpsisTokens.Px(4, s);
                var barX = rtl ? r.Right - bw : r.X;
                using var ap = FlatDraw.Rounded(new Rectangle(barX, r.Y + r.Height / 6, bw, r.Height * 2 / 3), OpsisTokens.RadiusBar);
                using var ab = new SolidBrush(t.Accent);
                g.FillPath(ab, ap);
                var ck = OpsisTokens.Px(14, s);
                var ckRect = new Rectangle(rtl ? r.X + pad : r.Right - pad - ck, r.Y + (r.Height - ck) / 2, ck, ck);
                Glyphs.Draw(g, GlyphKind.Check, ckRect, t.Accent);
                textRect.X += OpsisTokens.Px(6, s); textRect.Width -= OpsisTokens.Px(6, s) + ck + pad / 2;
                if (rtl) textRect.X += ck + pad / 2;
            }
            var flags = TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis | TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine;
            if (rtl) flags |= TextFormatFlags.RightToLeft | TextFormatFlags.Right;
            TextRenderer.DrawText(g, items[i], isSel ? bold : Font, textRect, t.Text, flags);
        }
        if (Focused && ShowFocusCues) FlatDraw.FocusRing(g, new Rectangle(0, 0, Width - 1, Height - 1), radius);
    }

    protected override void OnFontChanged(EventArgs e) { base.OnFontChanged(e); bold?.Dispose(); bold = null; }
    protected override void Dispose(bool disposing) { if (disposing) bold?.Dispose(); base.Dispose(disposing); }
}

/// <summary>
/// Single-line text input with the GearWin look: rounded border, the accent border while it has focus, the card colour when read-only, 55 % opacity when disabled.
/// Wraps a real borderless <see cref="TextBox"/> (so IME, caret, selection, accessibility, password char all work as usual).
/// </summary>
public class FlatTextBox : Control, IScaledControl
{
    private readonly TextBox inner = new() { BorderStyle = BorderStyle.None };
    private bool focused;

    public FlatTextBox()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
        Font = new Font("Segoe UI", OpsisTokens.FontBody * 0.75f);
        Height = OpsisTokens.ControlHeight;
        Width = 200;
        inner.Font = Font;
        Controls.Add(inner);
        inner.GotFocus += (_, _) => { focused = true; Invalidate(); };
        inner.LostFocus += (_, _) => { focused = false; Invalidate(); };
        inner.TextChanged += (_, _) => OnTextChanged(EventArgs.Empty);
        inner.EnabledChanged += (_, _) => Invalidate();
        OpsisLive.Bind(this, ApplyTheme, language: false);
    }

    public virtual float ScaleFactor => DeviceDpi / 96f;

    /// <summary>The wrapped text box (for apps that need the full API).</summary>
    public TextBox InnerTextBox => inner;

    public override string Text { get => inner.Text; set => inner.Text = value; }
    public bool ReadOnly { get => inner.ReadOnly; set { inner.ReadOnly = value; ApplyTheme(); } }
    public char PasswordChar { get => inner.PasswordChar; set => inner.PasswordChar = value; }
    public string PlaceholderText { get => inner.PlaceholderText; set => inner.PlaceholderText = value; }
    public bool IsFocused => focused;

    private void ApplyTheme()
    {
        var t = OpsisTheme.Current;
        inner.BackColor = inner.ReadOnly ? t.Surface : t.Background;
        inner.ForeColor = t.Text;
        Invalidate();
    }

    protected override void OnLayout(LayoutEventArgs e)
    {
        base.OnLayout(e);
        var s = ScaleFactor;
        var padX = OpsisTokens.Px(10, s);
        inner.Font = Font;
        inner.SetBounds(padX, (Height - inner.PreferredHeight) / 2, Math.Max(10, Width - 2 * padX), inner.PreferredHeight);
    }

    protected override void OnFontChanged(EventArgs e) { base.OnFontChanged(e); PerformLayout(); }
    protected override void OnEnabledChanged(EventArgs e) { base.OnEnabledChanged(e); inner.Enabled = Enabled; Invalidate(); }
    protected override void OnGotFocus(EventArgs e) { base.OnGotFocus(e); inner.Focus(); }

    protected override void OnPaint(PaintEventArgs e)
    {
        var t = OpsisTheme.Current;
        var g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        FlatDraw.ClearBackdrop(g, this);
        var r = new Rectangle(0, 0, Width - 1, Height - 1);
        using var path = FlatDraw.Rounded(r, FlatDraw.Radius(OpsisTokens.Px(OpsisTokens.RadiusControl, ScaleFactor), ScaleFactor));
        var back = inner.ReadOnly ? t.Surface : t.Background;
        if (!Enabled) back = FlatDraw.Blend(back, FlatDraw.Backdrop(this), 0.45);
        using (var b = new SolidBrush(back)) g.FillPath(b, path);
        var border = focused ? t.Accent : t.Border;
        using var pen = new Pen(border, focused ? Math.Max(2f, 2f * ScaleFactor / 1.5f) : 1f);
        g.DrawPath(pen, path);
    }
}

/// <summary>Themed tooltip (owner drawn: surface, border, text from <see cref="OpsisTheme"/> read at draw time, so a live theme change is followed).</summary>
public class FlatToolTip : ToolTip
{
    public FlatToolTip()
    {
        OwnerDraw = true;
        Popup += (_, e) =>
        {
            var font = SystemFonts.StatusFont ?? Control.DefaultFont;
            var text = GetToolTip(e.AssociatedControl!);
            var sz = TextRenderer.MeasureText(text, font, new Size(OpsisTokens.Px(320, (e.AssociatedControl?.DeviceDpi ?? 96) / 96f), 0), TextFormatFlags.WordBreak | TextFormatFlags.NoPrefix);
            var pad = OpsisTokens.Px(8, (e.AssociatedControl?.DeviceDpi ?? 96) / 96f);
            e.ToolTipSize = new Size(sz.Width + pad * 2, sz.Height + pad * 2);
        };
        Draw += (_, e) =>
        {
            var t = OpsisTheme.Current;
            using var shape = new GraphicsPath();
            shape.AddRectangle(e.Bounds);
            FlatDraw.FillSurface(e.Graphics, shape, e.Bounds, t.Surface);
            using (var pen = new Pen(OpsisTokens.HighContrast ? t.Text : t.Border)) e.Graphics.DrawRectangle(pen, 0, 0, e.Bounds.Width - 1, e.Bounds.Height - 1);
            var pad = OpsisTokens.Px(8, (e.AssociatedControl?.DeviceDpi ?? 96) / 96f);
            var rect = new Rectangle(pad, pad, e.Bounds.Width - pad * 2, e.Bounds.Height - pad * 2);
            var flags = TextFormatFlags.WordBreak | TextFormatFlags.NoPrefix;
            if (e.AssociatedControl?.RightToLeft == RightToLeft.Yes) flags |= TextFormatFlags.RightToLeft | TextFormatFlags.Right;
            TextRenderer.DrawText(e.Graphics, e.ToolTipText, SystemFonts.StatusFont, rect, t.Text, flags);
        };
    }
}
