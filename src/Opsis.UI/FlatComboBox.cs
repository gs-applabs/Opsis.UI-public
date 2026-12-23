using System.Drawing.Drawing2D;

namespace Opsis.UI;

/// <summary>
/// Rounded "button" that opens a flat drop-down list (no real ComboBox: its owner-draw is unreliable). Keyboard: Up/Down/Home/End change the
/// selection, F4 / Alt+Down / Space / Enter open the list. Optional small icons per item. Mirrors for right-to-left.
/// </summary>
public class FlatComboBox : Panel, IScaledControl
{
    private readonly List<string> items = new();
    private IReadOnlyList<Image?>? icons;
    private int selected = -1;
    private bool hot;
    private bool open;
    private long itemRevision;

    public event EventHandler? SelectedIndexChanged;

    public FlatComboBox()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.Selectable, true);
        TabStop = true;
        Height = 32;
        Width = 260;
        Cursor = Cursors.Hand;
        Font = new Font("Segoe UI", 9.5f);
        Margin = new Padding(0, 3, 0, 3);
        MouseEnter += (_, _) => { hot = true; Invalidate(); };
        MouseLeave += (_, _) => { hot = false; Invalidate(); };
        MouseUp += (_, e) => { if (e.Button == MouseButtons.Left) OpenDropdown(); };
    }

    public virtual float ScaleFactor => DeviceDpi / 96f;

    protected override AccessibleObject CreateAccessibilityInstance() => new Accessibility.ValueObject(this, AccessibleRole.ComboBox,
        () => SelectedItem ?? "", text => SelectedItem = text);

    public int Count => items.Count;
    public IReadOnlyList<string> Items => items;

    /// <summary>Font of the list and of the shown text (e.g. "Segoe UI Emoji" when items carry emoji).</summary>
    public Font ItemFont { get => Font; set => Font = value; }

    public string? SelectedItem
    {
        get => selected >= 0 && selected < items.Count ? items[selected] : null;
        set { var i = value is null ? -1 : items.IndexOf(value); if (i >= 0) SelectedIndex = i; }
    }

    public int SelectedIndex
    {
        get => selected;
        set
        {
            var next = value >= 0 && value < items.Count ? value : -1;
            if (next == selected) return;
            selected = next;
            Invalidate();
            AccessibilityNotifyClients(AccessibleEvents.ValueChange, -1);
            SelectedIndexChanged?.Invoke(this, EventArgs.Empty);
        }
    }

    /// <summary>Replaces the items without raising SelectedIndexChanged.</summary>
    public void SetItems(IEnumerable<string> newItems, int selectedIndex)
    {
        var snapshot = newItems.ToArray();
        items.Clear();
        items.AddRange(snapshot);
        itemRevision++;
        icons = null;
        selected = selectedIndex >= 0 && selectedIndex < items.Count ? selectedIndex : -1;
        Invalidate();
    }

    /// <summary>Same, selecting by text (first item when <paramref name="selectedItem"/> is null and there are items).</summary>
    public void SetItems(IEnumerable<string> newItems, string? selectedItem = null)
    {
        var snapshot = newItems.ToArray();
        items.Clear();
        items.AddRange(snapshot);
        itemRevision++;
        icons = null;
        selected = selectedItem is not null ? items.IndexOf(selectedItem) : items.Count > 0 ? 0 : -1;
        Invalidate();
    }

    /// <summary>Items with a small icon each (flags, app icons). The images stay owned by the caller.</summary>
    public void SetItems(IEnumerable<string> newItems, IReadOnlyList<Image?> itemIcons, string? selectedItem = null)
    {
        SetItems(newItems, selectedItem);
        icons = itemIcons;
    }

    /// <summary>Changes the selection without raising SelectedIndexChanged.</summary>
    public void SelectSilently(int index)
    {
        selected = index >= 0 && index < items.Count ? index : -1;
        Invalidate();
    }

    protected override void WndProc(ref Message m)
    {
        // A Panel's own UI Automation provider offers no value for a combo box. Leaving the UIA root request (-25) to
        // Windows makes it read the accessible object above through MSAA, which carries role and value.
        const int WmGetObject = 0x003D, UiaRootObjectId = -25;
        if (m.Msg == WmGetObject && unchecked((int)(long)m.LParam) == UiaRootObjectId) { DefWndProc(ref m); return; }
        base.WndProc(ref m);
    }

    protected override bool IsInputKey(Keys keyData) =>
        (keyData & ~Keys.Shift) is Keys.Up or Keys.Down or Keys.Home or Keys.End or Keys.F4 || base.IsInputKey(keyData);

    protected override void OnGotFocus(EventArgs e) { base.OnGotFocus(e); Invalidate(); }
    protected override void OnLostFocus(EventArgs e) { base.OnLostFocus(e); Invalidate(); }

    protected override void OnKeyDown(KeyEventArgs e)
    {
        base.OnKeyDown(e);
        if (!Enabled || items.Count == 0) return;
        int? target = e.KeyCode switch
        {
            Keys.Down when e.Alt => -2,
            Keys.Down => Math.Min(items.Count - 1, selected + 1),
            Keys.Up => Math.Max(0, selected - 1),
            Keys.Home => 0,
            Keys.End => items.Count - 1,
            Keys.F4 or Keys.Space or Keys.Enter => -2,
            _ => null
        };
        if (target is null) return;
        e.Handled = e.SuppressKeyPress = true;
        if (target == -2) OpenDropdown();
        else SelectedIndex = target.Value;
    }

    private void OpenDropdown()
    {
        if (items.Count == 0 || !Enabled || open || IsDisposed) return;
        var revision = itemRevision;
        open = true;
        Invalidate();

        var t = OpsisTheme.Current;
        var itemHeight = TextRenderer.MeasureText("Ag", Font).Height + (int)Math.Round(10 * ScaleFactor);
        var workArea = Screen.FromControl(this).WorkingArea;
        // Let the native dropdown choose its available vertical space and scrolling.
        // Fixed height proportional to item count could extend beyond the monitor.
        var menuWidth = Math.Min(Math.Max(1, Width), Math.Max(1, workArea.Width - 8));
        var menu = new ContextMenuStrip { Renderer = new FlatMenuRenderer(),
            BackColor = OpsisTokens.HighContrast ? SystemColors.Window : t.Surface,
            Font = Font, ShowImageMargin = icons is not null, AutoSize = true,
            MaximumSize = new Size(Math.Max(1, workArea.Width - 8), Math.Max(1, workArea.Height - 8)) };
        for (var i = 0; i < items.Count; i++)
        {
            var index = i;
            var item = new ToolStripMenuItem(items[i])
            {
                Checked = index == selected, ForeColor = t.Text, AutoSize = false, Size = new Size(menuWidth, itemHeight)
            };
            if (icons is not null && i < icons.Count && icons[i] is { } image) { item.Image = image; item.ImageScaling = ToolStripItemImageScaling.None; }
            // A live refresh may replace/reorder items while the menu is open.
            // Never select an unrelated item at the same old index.
            item.Click += (_, _) => { if (!IsDisposed && revision == itemRevision) SelectedIndex = index; };
            menu.Items.Add(item);
        }
        menu.MinimumSize = new Size(menuWidth, 0);
        if (RightToLeft == RightToLeft.Yes) menu.RightToLeft = RightToLeft.Yes;
        // No direct Dispose() here: the drop-down is still inside its own closing code when Closed is raised (a re-entrant Dispose crashes).
        // 0.4.0: dispose it AFTER the closing code, otherwise every open leaked a ContextMenuStrip with all its items (window handles).
        menu.Closed += (_, _) =>
        {
            open = false; Invalidate();
            if (IsHandleCreated && !IsDisposed) BeginInvoke(new Action(menu.Dispose)); else menu.Dispose();
        };
        try { menu.Show(this, new Point(0, Height)); }
        catch
        {
            open = false;
            menu.Dispose();
            Invalidate();
            throw;
        }
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        var t = OpsisTheme.Current;
        var g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        FlatDraw.ClearBackdrop(g, this);
        var rtl = RightToLeft == RightToLeft.Yes;
        var scale = ScaleFactor;
        var radius = FlatDraw.Radius((int)Math.Round(7 * scale), scale);
        var highContrast = OpsisTokens.HighContrast;
        var fill = highContrast ? SystemColors.Window : open || hot ? FlatDraw.SurfaceHover : t.Surface;
        var foreground = highContrast ? (Enabled ? SystemColors.WindowText : SystemColors.GrayText)
            : Enabled ? FlatDraw.ReadableForeground(t.Text, fill) : t.TextMuted;

        var rect = new Rectangle(0, 0, Width - 1, Height - 1);
        using (var path = FlatDraw.Rounded(rect, radius))
        {
            FlatDraw.FillSurface(g, path, rect, fill);
            using var pen = new Pen(highContrast ? foreground : open ? t.Accent : t.Border);
            g.DrawPath(pen, path);
            FlatDraw.GlassRim(g, path, rect);
        }

        var pad = (int)Math.Round(12 * scale);
        var chevronRoom = (int)Math.Round(38 * scale);
        var textX = rtl ? chevronRoom - pad : pad;
        var textWidth = Math.Max(0, Width - chevronRoom - (rtl ? 0 : 0));
        if (icons is not null && selected >= 0 && selected < icons.Count && icons[selected] is { } icon)
        {
            var iconX = rtl ? Width - pad - icon.Width : pad;
            g.DrawImage(icon, iconX, (Height - icon.Height) / 2f, icon.Width, icon.Height);
            var used = icon.Width + (int)Math.Round(8 * scale);
            if (!rtl) textX += used;
            textWidth = Math.Max(0, textWidth - used);
        }
        var text = SelectedItem ?? "";
        var flags = TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis | TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine;
        if (rtl) flags |= TextFormatFlags.RightToLeft | TextFormatFlags.Right;
        TextRenderer.DrawText(g, text, Font, new Rectangle(textX, 0, textWidth, Height), foreground, flags);

        using var chevron = new Pen(highContrast ? foreground : FlatDraw.ReadableForeground(t.TextMuted, fill, 3), Math.Max(1.6f, 1.6f * scale)) { StartCap = LineCap.Round, EndCap = LineCap.Round };
        float cx = rtl ? 18 * scale : Width - 18 * scale, cy = Height / 2f - 1.5f;
        var arm = 4 * scale;
        g.DrawLines(chevron, new[] { new PointF(cx - arm, cy - arm / 2), new PointF(cx, cy + arm / 2), new PointF(cx + arm, cy - arm / 2) });
        if (Focused && ShowFocusCues)
            FlatDraw.FocusRing(g, rect, radius, FlatDraw.ReadableForeground(highContrast ? foreground : t.Accent, fill, 3), Math.Max(2f, 2f * scale));
    }
}

/// <summary>Flat look for drop-down menus: no gradients, accent text for the hot item, the theme's surface and border.</summary>
public class FlatMenuRenderer : ToolStripProfessionalRenderer
{
    public FlatMenuRenderer() : base(new FlatColors()) { }

    protected override void OnRenderToolStripBackground(ToolStripRenderEventArgs e)
    {
        if (e.ToolStrip is ToolStripDropDown && FlatDraw.Glass is { Gloss: > 0 } && !OpsisTokens.HighContrast)
        {
            var bounds = e.AffectedBounds;
            if (bounds.Width > 1 && bounds.Height > 1)
            {
                using var path = new GraphicsPath();
                path.AddRectangle(bounds);
                FlatDraw.FillSurface(e.Graphics, path, bounds, OpsisTheme.Current.Surface);
                return;
            }
        }
        base.OnRenderToolStripBackground(e);
    }


    protected override void OnRenderItemText(ToolStripItemTextRenderEventArgs e)
    {
        if (OpsisTokens.HighContrast)
        {
            e.TextColor = !e.Item.Enabled ? SystemColors.GrayText : e.Item.Selected ? SystemColors.HighlightText : SystemColors.WindowText;
            base.OnRenderItemText(e);
            return;
        }
        var t = OpsisTheme.Current;
        e.TextColor = !e.Item.Enabled ? t.TextMuted : e.Item.Selected && e.Item is ToolStripMenuItem
            ? FlatDraw.ReadableForeground(t.Accent, FlatDraw.SurfaceHover)
            : FlatDraw.ReadableForeground(t.Text, t.Surface);
        base.OnRenderItemText(e);
    }

    protected override void OnRenderToolStripBorder(ToolStripRenderEventArgs e)
    {
        using var pen = new Pen(OpsisTokens.HighContrast ? SystemColors.WindowText : OpsisTheme.Current.Border);
        e.Graphics.DrawRectangle(pen, 0, 0, e.ToolStrip.Width - 1, e.ToolStrip.Height - 1);
    }

    protected override void OnRenderItemCheck(ToolStripItemImageRenderEventArgs e)
    {
        var g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        var theme = OpsisTheme.Current;
        var surface = e.Item.Selected ? FlatDraw.SurfaceHover : theme.Surface;
        var check = OpsisTokens.HighContrast ? (e.Item.Selected ? SystemColors.HighlightText : SystemColors.WindowText)
            : FlatDraw.ReadableForeground(theme.Accent, surface, 3);
        using var pen = new Pen(check, 2f) { StartCap = LineCap.Round, EndCap = LineCap.Round };
        var r = e.ImageRectangle;
        g.DrawLines(pen, new[] { new PointF(r.Left + 2, r.Top + r.Height / 2f), new PointF(r.Left + r.Width / 2.5f, r.Bottom - 3), new PointF(r.Right - 2, r.Top + 2) });
    }

    private sealed class FlatColors : ProfessionalColorTable
    {
        private static IOpsisTheme T => OpsisTheme.Current;
        private static Color Surface => OpsisTokens.HighContrast ? SystemColors.Window : T.Surface;
        private static Color Border => OpsisTokens.HighContrast ? SystemColors.WindowText : T.Border;
        private static Color Selected => OpsisTokens.HighContrast ? SystemColors.Highlight : FlatDraw.SurfaceHover;
        public override Color MenuItemSelected => Selected;
        public override Color MenuItemSelectedGradientBegin => Selected;
        public override Color MenuItemSelectedGradientEnd => Selected;
        public override Color MenuItemBorder => Selected;
        public override Color MenuBorder => Border;
        public override Color ToolStripDropDownBackground => Surface;
        public override Color ImageMarginGradientBegin => Surface;
        public override Color ImageMarginGradientMiddle => Surface;
        public override Color ImageMarginGradientEnd => Surface;
        public override Color SeparatorDark => Border;
        public override Color SeparatorLight => Border;
    }
}
