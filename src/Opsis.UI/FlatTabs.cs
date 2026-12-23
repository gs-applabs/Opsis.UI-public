namespace Opsis.UI;

/// <summary>
/// A strip of tab headers (text with an accent underline under the selected one). It only draws the headers and raises
/// <see cref="SelectedIndexChanged"/>; the owner shows the matching page. Left/Right (mirrored in right-to-left), Home and End move the selection.
/// </summary>
public class FlatTabs : Control, IScaledControl
{
    private readonly List<string> tabs = new();
    private readonly List<Rectangle> rects = new();
    private int selected = -1;
    private int hover = -1;

    public event EventHandler? SelectedIndexChanged;

    public FlatTabs()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw | ControlStyles.Selectable, true);
        TabStop = true;
        Font = new Font("Segoe UI", 9.5f);
        Height = 36;
        Cursor = Cursors.Hand;
    }

    public virtual float ScaleFactor => DeviceDpi / 96f;

    public IReadOnlyList<string> Tabs => tabs;

    protected override AccessibleObject CreateAccessibilityInstance() => new Accessibility.ItemsObject(this, AccessibleRole.PageTabList, AccessibleRole.PageTab,
        () => tabs, () => selected, i => SelectedIndex = i,
        i => HeaderBounds() is var headers && i < headers.Count ? headers[i] : Rectangle.Empty);

    public int SelectedIndex
    {
        get => selected;
        set
        {
            var v = tabs.Count == 0 ? -1 : Math.Clamp(value, 0, tabs.Count - 1);
            if (v == selected) return;
            selected = v;
            Invalidate();
            AccessibilityNotifyClients(AccessibleEvents.Selection, v);
            SelectedIndexChanged?.Invoke(this, EventArgs.Empty);
        }
    }

        private int tabsVersion;
    private (int, int, int, RightToLeft, int, string, int) cacheKey;

/// <summary>Replaces the headers; the selection is set without raising the event.</summary>
    public void SetTabs(IEnumerable<string> titles, int selectedIndex = 0)
    {
        tabs.Clear();
        tabs.AddRange(titles);
        tabsVersion++;
        selected = tabs.Count == 0 ? -1 : Math.Clamp(selectedIndex, 0, tabs.Count - 1);
        Invalidate();
    }

    /// <summary>The header rectangles for the current width, in reading order (mirrored in right-to-left).</summary>
    public IReadOnlyList<Rectangle> HeaderBounds()
    {
        // 0.4.0 (plan 9.2): cached - the mouse-move hit test used to re-measure every title on every move.
        var key = (Width, Height, DeviceDpi, RightToLeft, Font.Height, Font.Name, tabsVersion);
        if (rects.Count == tabs.Count && cacheKey.Equals(key)) return rects;
        cacheKey = key;
        rects.Clear();
        var pad = (int)Math.Round(16 * ScaleFactor);
        var rtl = RightToLeft == RightToLeft.Yes;
        var x = rtl ? Width : 0;
        foreach (var title in tabs)
        {
            var w = TextRenderer.MeasureText(title, Font).Width + pad * 2;
            x = rtl ? x - w : x;
            rects.Add(new Rectangle(x, 0, w, Height));
            x = rtl ? x : x + w;
        }
        return rects;
    }

    protected override bool IsInputKey(Keys keyData) =>
        (keyData & ~Keys.Shift) is Keys.Left or Keys.Right or Keys.Home or Keys.End || base.IsInputKey(keyData);

    protected override void OnKeyDown(KeyEventArgs e)
    {
        base.OnKeyDown(e);
        if (tabs.Count == 0) return;
        var forward = RightToLeft == RightToLeft.Yes ? Keys.Left : Keys.Right;
        var back = RightToLeft == RightToLeft.Yes ? Keys.Right : Keys.Left;
        int? next = e.KeyCode == forward ? selected + 1 : e.KeyCode == back ? selected - 1 : e.KeyCode == Keys.Home ? 0 : e.KeyCode == Keys.End ? tabs.Count - 1 : null;
        if (next is null) return;
        e.Handled = e.SuppressKeyPress = true;
        SelectedIndex = next.Value;
    }

    private int IndexAt(Point p)
    {
        var bounds = HeaderBounds();
        for (var i = 0; i < bounds.Count; i++) if (bounds[i].Contains(p)) return i;
        return -1;
    }

    protected override void OnMouseMove(MouseEventArgs e)
    {
        base.OnMouseMove(e);
        var i = IndexAt(e.Location);
        if (i != hover) { hover = i; Invalidate(); }
    }

    protected override void OnMouseLeave(EventArgs e) { base.OnMouseLeave(e); hover = -1; Invalidate(); }
    protected override void OnGotFocus(EventArgs e) { base.OnGotFocus(e); Invalidate(); }
    protected override void OnLostFocus(EventArgs e) { base.OnLostFocus(e); Invalidate(); }

    protected override void OnMouseDown(MouseEventArgs e)
    {
        base.OnMouseDown(e);
        if (e.Button != MouseButtons.Left) return;
        Focus();
        var i = IndexAt(e.Location);
        if (i >= 0) SelectedIndex = i;
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        var t = OpsisTheme.Current;
        var g = e.Graphics;
        FlatDraw.ClearBackdrop(g, this);
        var bounds = HeaderBounds();
        var rtl = RightToLeft == RightToLeft.Yes;
        var line = Math.Max(2, (int)Math.Round(2 * ScaleFactor));
        using (var border = new Pen(t.Border)) g.DrawLine(border, 0, Height - 1, Width, Height - 1);
        for (var i = 0; i < bounds.Count; i++)
        {
            var r = bounds[i];
            var active = i == selected;
            if (!active && i == hover)
                using (var brush = new SolidBrush(FlatDraw.SurfaceHover)) g.FillRectangle(brush, r.X, r.Y, r.Width, r.Height - line);
            var flags = TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine;
            if (rtl) flags |= TextFormatFlags.RightToLeft;
            TextRenderer.DrawText(g, tabs[i], Font, new Rectangle(r.X, r.Y, r.Width, r.Height - line), active ? t.Text : t.TextMuted, flags);
            if (active)
                using (var brush = new SolidBrush(t.Accent)) g.FillRectangle(brush, r.X, Height - line, r.Width, line);
        }
        if (Focused && ShowFocusCues && selected >= 0 && selected < bounds.Count)
            FlatDraw.FocusRing(g, Rectangle.Inflate(bounds[selected], -2, -2), 6);
    }
}
