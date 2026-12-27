using System.Drawing.Drawing2D;
using System.Globalization;
using System.Runtime.CompilerServices;

namespace Opsis.UI;

/// <summary>One spacing scale for every settings page of the family (plan 2.1.8): 4 / 8 / 12 / 16 / 24 / 32 px at 100 %, multiplied by the DPI of the control.</summary>
public static class SettingsMetrics
{
    private static readonly int[] Steps = { 0, 4, 8, 12, 16, 24, 32 };

    /// <summary>Step 1..6 of the scale in device pixels (1 = 4 px, 4 = 16 px, 6 = 32 px at 100 %).</summary>
    public static int Space(int step, Control c) => (int)Math.Round(Steps[Math.Clamp(step, 0, 6)] * (c.DeviceDpi / 96f));

    /// <summary>Minimum height of a settings row (a touch/mouse friendly target).</summary>
    public static int MinRowHeight(Control c) => (int)Math.Round(48 * (c.DeviceDpi / 96f));

    /// <summary>Width below which the editor of a row moves under its text instead of beside it.</summary>
    public static int MinTextWidth(Control c) => (int)Math.Round(200 * (c.DeviceDpi / 96f));
}

/// <summary>
/// One setting: a short title, ONE line of description (the long explanation goes in <see cref="MoreText"/>, shown as a tooltip) and the editor
/// (toggle, combo box, slider, button). When the row is too narrow for text + editor side by side, the editor goes under the text and is never wider than the row,
/// so nothing is clipped (plan R.1) at any width or DPI.
/// </summary>
public class SettingsRow : Panel
{
    private readonly Label title = new() { AutoSize = false, AutoEllipsis = true, UseMnemonic = false };
    private readonly Label description = new() { AutoSize = false, AutoEllipsis = true, UseMnemonic = false };
    private readonly ToolTip tip = new();
    private Control? editor;
    private string? inheritedName, inheritedDescription;
    private Font? titleFont;
    private string moreText = "";
    private readonly List<string> keywords = new();
    private IDisposable? live;

    public SettingsRow()
    {
        SetStyle(ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
        Controls.Add(title);
        Controls.Add(description);
        live = OpsisLive.Bind(this, ApplyColors);
    }

    public string Title { get => title.Text; set { title.Text = value; UpdateEditorAccessibility(); Relayout(); } }
    public string Description { get => description.Text; set { description.Text = value; UpdateEditorAccessibility(); Relayout(); } }

    /// <summary>The long explanation (tooltip on the title and the description).</summary>
    public string MoreText { get => moreText; set { moreText = value ?? ""; tip.SetToolTip(title, moreText); tip.SetToolTip(description, moreText); } }

    /// <summary>Extra words the search also matches (synonyms, translated names).</summary>
    public IList<string> Keywords => keywords;

    public Control? Editor
    {
        get => editor;
        set
        {
            if (ReferenceEquals(editor, value)) return;
            if (editor != null) Controls.Remove(editor);
            editor = value;
            inheritedName = inheritedDescription = null;
            if (editor != null) Controls.Add(editor);
            UpdateEditorAccessibility();
            Relayout();
        }
    }

    // Supply accessible labels for native editors when the consumer has not provided its own.
    // Do not replace caller-supplied names or descriptions, including plugin-specific context.
    private void UpdateEditorAccessibility()
    {
        if (editor == null) return;
        if (string.IsNullOrWhiteSpace(editor.AccessibleName) || editor.AccessibleName == inheritedName)
        {
            inheritedName = string.IsNullOrWhiteSpace(Title) ? null : Title;
            editor.AccessibleName = inheritedName;
        }
        if (string.IsNullOrWhiteSpace(editor.AccessibleDescription) || editor.AccessibleDescription == inheritedDescription)
        {
            inheritedDescription = string.IsNullOrWhiteSpace(Description) ? null : Description;
            editor.AccessibleDescription = inheritedDescription;
        }
    }

    /// <summary>True when the search text is found in the title, the description, the long text or a keyword (case and accent insensitive).</summary>
    public virtual bool Matches(string query)
    {
        if (string.IsNullOrWhiteSpace(query)) return true;
        var ci = CultureInfo.CurrentCulture.CompareInfo;
        bool Has(string s) => s.Length > 0 && ci.IndexOf(s, query.Trim(), CompareOptions.IgnoreCase | CompareOptions.IgnoreNonSpace) >= 0;
        return Has(Title) || Has(Description) || Has(moreText) || keywords.Any(Has);
    }

    /// <summary>Lays the row out for <paramref name="width"/> and returns its height; used by the card (and by tests).</summary>
    public int LayoutFor(int width)
    {
        EnsureFonts();
        width = Math.Max(0, width);
        // During narrow docking/resize transitions the old 40px floor
        // exceeded the actual host, especially in RTL where X became negative.
        var padX = Math.Min(SettingsMetrics.Space(4, this), width / 4);
        var padY = SettingsMetrics.Space(2, this);
        var gap = SettingsMetrics.Space(3, this);
        var avail = width - padX * 2;
        var editorSize = editor is null ? Size.Empty : editor.GetPreferredSize(Size.Empty);
        if (editor is FlatSlider or FlatComboBox) editorSize = new Size(Math.Max(editor.Width, (int)Math.Round(180 * DeviceDpi / 96f)), editor.Height);
        var titleH = TextRenderer.MeasureText("Ag", title.Font).Height;
        var descH = description.Text.Length == 0 ? 0 : TextRenderer.MeasureText("Ag", description.Font).Height;
        var textH = titleH + descH;
        var rtl = RightToLeft == RightToLeft.Yes;
        int height;

        var side = editor is null || avail - editorSize.Width - gap >= SettingsMetrics.MinTextWidth(this);
        if (side)
        {
            var textW = editor is null ? avail : avail - editorSize.Width - gap;
            var h = Math.Max(textH, editorSize.Height);
            height = Math.Max(SettingsMetrics.MinRowHeight(this), h + padY * 2);
            var textX = rtl ? width - padX - textW : padX;
            Place(title, textX, (height - textH) / 2, textW, titleH);
            Place(description, textX, (height - textH) / 2 + titleH, textW, descH);
            if (editor != null)
            {
                var ex = rtl ? padX : width - padX - editorSize.Width;
                editor.SetBounds(ex, (height - editorSize.Height) / 2, editorSize.Width, editorSize.Height);
            }
        }
        else
        {
            var ew = Math.Min(editorSize.Width, avail);
            height = Math.Max(SettingsMetrics.MinRowHeight(this), padY + textH + gap + editorSize.Height + padY);
            Place(title, padX, padY, avail, titleH);
            Place(description, padX, padY + titleH, avail, descH);
            editor!.SetBounds(rtl ? width - padX - ew : padX, padY + textH + gap, ew, editorSize.Height);
        }
        SetBounds(Left, Top, width, height);
        return height;
    }

    private static void Place(Control c, int x, int y, int w, int h) { c.SetBounds(x, y, Math.Max(0, w), Math.Max(0, h)); c.Visible = w > 0 && h > 0; }

    private void Relayout() { if (Width > 0) LayoutFor(Width); }

    private void EnsureFonts()
    {
        if (titleFont != null && titleFont.FontFamily.Name == Font.FontFamily.Name && Math.Abs(titleFont.Size - Font.Size) < 0.01f) return;
        var old = titleFont;
        titleFont = new Font(Font, FontStyle.Bold);
        title.Font = titleFont;
        description.Font = Font;
        old?.Dispose();
    }

    private void ApplyColors()
    {
        var t = OpsisTheme.Current;
        BackColor = t.Surface; // children (FlatToggle, combo boxes ...) paint their backdrop from the parent's BackColor: the card surface, not the page
        title.ForeColor = t.Text; title.BackColor = Color.Transparent;
        description.ForeColor = t.TextMuted; description.BackColor = Color.Transparent;
        Invalidate();
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        base.OnPaint(e);
        using var pen = new Pen(Color.FromArgb(90, OpsisTheme.Current.Border));
        e.Graphics.DrawLine(pen, SettingsMetrics.Space(4, this), Height - 1, Width - SettingsMetrics.Space(4, this), Height - 1);
    }

    protected override void OnFontChanged(EventArgs e) { base.OnFontChanged(e); Relayout(); }

    protected override void Dispose(bool disposing)
    {
        if (disposing) { live?.Dispose(); tip.Dispose(); titleFont?.Dispose(); }
        base.Dispose(disposing);
    }
}

/// <summary>A collapsible "Advanced" group inside a card: rarely used rows stay hidden until the user opens it (or a search finds something inside).</summary>
public class AdvancedSection : Panel
{
    private readonly FlatButton header = new() { AutoSize = false, Cursor = Cursors.Hand };
    private readonly List<SettingsRow> rows = new();
    // Search state belongs to this section; Control.Tag is reserved for consumers.
    private readonly HashSet<Control> filteredOut = new();

    internal void SetSearchMatch(Control control, bool match)
    {
        if (match) filteredOut.Remove(control);
        else filteredOut.Add(control);
    }
    private bool expanded;
    private string title = "";
    private bool customTitle;

    public AdvancedSection()
    {
        Controls.Add(header);
        header.Click += (_, _) => Expanded = !Expanded;
        title = OpsisStrings.T("ui.advanced");
        UpdateHeader();
        OpsisStrings.LanguageChanged += OnLanguage;
        live = OpsisLive.Bind(this, () => BackColor = OpsisTheme.Current.Surface);
    }

    private IDisposable? live;

    public event EventHandler? ExpandedChanged;

    public string Title
    {
        get => title;
        set
        {
            customTitle = !string.IsNullOrWhiteSpace(value);
            title = customTitle ? value : OpsisStrings.T("ui.advanced");
            UpdateHeader();
        }
    }

    public bool Expanded
    {
        get => expanded;
        set { if (expanded == value) return; expanded = value; UpdateHeader(); ExpandedChanged?.Invoke(this, EventArgs.Empty); }
    }

    public IReadOnlyList<SettingsRow> Rows => rows;

    private readonly List<Control> extras = new();

    /// <summary>0.4.3: other controls of the app (a FlatToggle row, a panel with its own layout), shown while the group is open.</summary>
    public IReadOnlyList<Control> Extras => extras;

    public void Add(SettingsRow row) { rows.Add(row); Controls.Add(row); }

    public void AddControl(Control control) { extras.Add(control); Controls.Add(control); control.Visible = expanded; }

    private void UpdateHeader() { header.Text = (expanded ? "▾ " : "▸ ") + title; }

    private void OnLanguage()
    {
        if (IsDisposed || customTitle) return;
        void RefreshDefault()
        {
            if (IsDisposed || customTitle) return;
            title = OpsisStrings.T("ui.advanced");
            UpdateHeader();
        }
        if (InvokeRequired) { try { BeginInvoke(new Action(RefreshDefault)); } catch (InvalidOperationException) { } }
        else RefreshDefault();
    }

    public int LayoutFor(int width)
    {
        var h = SettingsMetrics.MinRowHeight(this);
        header.SetBounds(SettingsMetrics.Space(4, this), 0, Math.Max(60, width - SettingsMetrics.Space(4, this) * 2), h);
        var y = h;
        foreach (var r in rows)
        {
            r.Visible = expanded && !filteredOut.Contains(r);
            if (!r.Visible) continue;
            r.Top = y; r.Left = 0;
            y += r.LayoutFor(width);
        }
        foreach (var c in extras)
        {
            c.Visible = expanded && !filteredOut.Contains(c);
            if (!c.Visible) continue;
            y += SettingsCard.PlaceControl(c, y, width, this) + SettingsMetrics.Space(1, this);
        }
        SetBounds(Left, Top, width, y);
        return y;
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing) { OpsisStrings.LanguageChanged -= OnLanguage; live?.Dispose(); }
        base.Dispose(disposing);
    }
}

/// <summary>A titled group of rows on a rounded surface, with an optional "Reset" for just this section.</summary>
public class SettingsCard : Panel
{
    private readonly Label title = new() { AutoSize = false, AutoEllipsis = true, UseMnemonic = false };
    private readonly Label description = new() { AutoSize = false, AutoEllipsis = true, UseMnemonic = false };
    private readonly FlatButton reset = new() { AutoSize = false, Visible = false };
    private readonly List<Control> items = new();
    private Font? titleFont;
    private IDisposable? live;

    public SettingsCard()
    {
        SetStyle(ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
        Controls.Add(title); Controls.Add(description); Controls.Add(reset);
        reset.Click += (_, _) => ResetRequested?.Invoke(this, EventArgs.Empty);
        reset.Text = OpsisStrings.T("ui.reset");
        live = OpsisLive.Bind(this, () =>
        {
            var t = OpsisTheme.Current;
            BackColor = t.Surface; // see SettingsRow: the children's backdrop
            title.ForeColor = t.Text; description.ForeColor = t.TextMuted;
            title.BackColor = description.BackColor = Color.Transparent;
            reset.Text = OpsisStrings.T("ui.reset");
            Invalidate();
        });
    }

    /// <summary>Raised by the section's Reset button: the owner puts the section's settings back to their defaults.</summary>
    public event EventHandler? ResetRequested;

    public string Title { get => title.Text; set => title.Text = value; }
    public string Description { get => description.Text; set => description.Text = value; }
    public bool ShowReset { get => reset.Visible; set => reset.Visible = value; }
    public IReadOnlyList<Control> Items => items;

    public void Add(SettingsRow row) { items.Add(row); Controls.Add(row); }
    public void Add(AdvancedSection section)
    {
        items.Add(section); Controls.Add(section);
        // opening/closing the group changes its height: the page must lay out again (otherwise the click seems to do nothing)
        section.ExpandedChanged += (_, _) =>
        {
            Control? p = Parent;
            while (p != null && p is not SettingsPage) p = p.Parent;
            if (p is SettingsPage page) page.DoLayoutPage(); else LayoutFor(Width);
        };
    }

    /// <summary>0.4.3: any control of the app (a FlatToggle row, a flow panel with its own rows). A FlatToggle takes the width of the card; other controls keep their size.</summary>
    public void AddControl(Control control) { items.Add(control); Controls.Add(control); }

    /// <summary>Puts a plain control at the left padding of a card/section at <paramref name="y"/> and returns its height. FlatToggle rows follow the card width; others are limited to it.</summary>
    internal static int PlaceControl(Control c, int y, int width, Control scaleOwner)
    {
        var pad = SettingsMetrics.Space(4, scaleOwner);
        var avail = Math.Max(60, width - pad * 2);
        if (c is FlatToggle toggle)
        {
            toggle.RowWidth = (int)Math.Round(avail / (scaleOwner.DeviceDpi / 96f));
            toggle.Size = toggle.GetPreferredSize(Size.Empty);
        }
        else
        {
            if (c is FlowLayoutPanel flow && flow.AutoSize) flow.MaximumSize = new Size(avail, 0);
            else if (c.Width > avail) c.Width = avail;
        }
        c.Left = pad; c.Top = y;
        return c.Height;
    }

    private static bool ControlMatches(Control c, string query)
    {
        bool Has(string? s) => !string.IsNullOrEmpty(s) && Matches(s, query);
        if (Has(c.Text) || (c is FlatToggle t && Has(t.Description))) return true;
        foreach (Control child in c.Controls) if (ControlMatches(child, query)) return true;
        return false;
    }

    /// <summary>All rows of the card, including the ones inside advanced sections.</summary>
    public IEnumerable<Control> AllControls => items.SelectMany(i => i is AdvancedSection a ? a.Extras : new[] { i });

    public IEnumerable<SettingsRow> AllRows => items.SelectMany(i => i is SettingsRow r ? new[] { r } : i is AdvancedSection a ? a.Rows : Array.Empty<SettingsRow>());

    /// <summary>Applies a search: returns how many rows match; rows that do not match are hidden, an advanced section with a match opens.</summary>
    public int ApplyFilter(string query)
    {
        var searching = !string.IsNullOrWhiteSpace(query);
        var titleHit = searching && (Matches(title.Text, query) || Matches(description.Text, query));
        var count = 0;
        foreach (var item in items)
        {
            if (item is SettingsRow r)
            {
                var hit = !searching || titleHit || r.Matches(query);
                r.Visible = hit; if (hit) count++;
            }
            else if (item is not AdvancedSection)
            {
                var hit = !searching || titleHit || ControlMatches(item, query);
                item.Visible = hit; if (hit) count++;
            }
            else if (item is AdvancedSection a)
            {
                var any = false;
                foreach (var extra in a.Extras)
                {
                    var hitX = !searching || titleHit || ControlMatches(extra, query);
                    a.SetSearchMatch(extra, hitX);
                    if (hitX) { any = true; count++; }
                }
                foreach (var r2 in a.Rows)
                {
                    var hit = !searching || titleHit || r2.Matches(query);
                    a.SetSearchMatch(r2, hit);
                    if (hit) { any = true; count++; }
                }
                a.Visible = any || !searching;
                if (searching && any) a.Expanded = true;
            }
        }
        Visible = !searching || count > 0;
        return count;
    }

    private static bool Matches(string text, string q) =>
        text.Length > 0 && CultureInfo.CurrentCulture.CompareInfo.IndexOf(text, q.Trim(), CompareOptions.IgnoreCase | CompareOptions.IgnoreNonSpace) >= 0;

    public int LayoutFor(int width)
    {
        if (titleFont == null || titleFont.FontFamily.Name != Font.FontFamily.Name || Math.Abs(titleFont.Size - Font.Size * 1.15f) > 0.05f)
        {
            var old = titleFont;
            titleFont = new Font(Font.FontFamily, Font.Size * 1.15f, FontStyle.Bold);
            title.Font = titleFont; description.Font = Font;
            old?.Dispose();
        }
        var pad = SettingsMetrics.Space(4, this);
        var rtl = RightToLeft == RightToLeft.Yes;
        var titleH = TextRenderer.MeasureText("Ag", title.Font).Height;
        var descH = description.Text.Length == 0 ? 0 : TextRenderer.MeasureText("Ag", description.Font).Height;
        var resetSize = reset.Visible ? new Size(Math.Max(TextRenderer.MeasureText(reset.Text, reset.Font).Width + SettingsMetrics.Space(5, this), SettingsMetrics.Space(6, this) * 2), SettingsMetrics.Space(5, this) + SettingsMetrics.Space(2, this)) : Size.Empty;
        var textW = Math.Max(40, width - pad * 2 - (reset.Visible ? resetSize.Width + SettingsMetrics.Space(2, this) : 0));
        title.SetBounds(rtl ? width - pad - textW : pad, pad, textW, titleH);
        description.Visible = descH > 0;
        description.SetBounds(rtl ? width - pad - textW : pad, pad + titleH, textW, descH);
        if (reset.Visible) reset.SetBounds(rtl ? pad : width - pad - resetSize.Width, pad, resetSize.Width, resetSize.Height);
        var y = pad + Math.Max(titleH + descH, reset.Visible ? resetSize.Height : 0) + SettingsMetrics.Space(2, this);
        foreach (var item in items)
        {
            if (!item.Visible && item is not AdvancedSection) continue;
            if (item is AdvancedSection { Visible: false }) continue;
            item.Left = 0; item.Top = y;
            y += item switch { SettingsRow r => r.LayoutFor(width), AdvancedSection a => a.LayoutFor(width), _ => PlaceControl(item, y, width, this) + SettingsMetrics.Space(1, this) };
        }
        y += SettingsMetrics.Space(2, this);
        SetBounds(Left, Top, width, y);
        return y;
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        var t = OpsisTheme.Current;
        var g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.Clear(Parent?.BackColor ?? t.Background);
        var rect = new Rectangle(0, 0, Width - 1, Height - 1);
        using var path = FlatDraw.Rounded(rect, Math.Max(4, FlatDraw.Radius(8, DeviceDpi / 96f)));
        FlatDraw.FillSurface(g, path, rect, t.Surface);
        using (var pen = new Pen(t.Border)) g.DrawPath(pen, path);
        FlatDraw.GlassRim(g, path, rect);
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing) { live?.Dispose(); titleFont?.Dispose(); }
        base.Dispose(disposing);
    }
}

/// <summary>
/// A page of cards in ONE column, with the shared spacing scale, no horizontal scroll bar (cards follow the width) and a search filter.
/// Scroll position is kept by <see cref="StableScrollPanel"/>.
/// </summary>
public class SettingsPage : StableScrollPanel
{
    private readonly List<SettingsCard> cards = new();
    private readonly Label noMatch = new() { AutoSize = false, Visible = false, UseMnemonic = false, TextAlign = ContentAlignment.MiddleCenter };
    private bool laying;
    private string query = "";
    private IDisposable? live;

    public SettingsPage()
    {
        AutoScroll = true;
        Controls.Add(noMatch);
        live = OpsisLive.Bind(this, () =>
        {
            BackColor = OpsisTheme.Current.Background;
            noMatch.ForeColor = OpsisTheme.Current.TextMuted; noMatch.BackColor = BackColor;
            noMatch.Text = OpsisStrings.T("ui.noMatch");
        });
    }

    public IReadOnlyList<SettingsCard> Cards => cards;

    public void AddCard(SettingsCard card) { cards.Add(card); Controls.Add(card); DoLayoutPage(); }

    /// <summary>Filters all rows by the text (empty = show everything, advanced sections back as they were). Returns the number of matching rows.</summary>
    public int ApplyFilter(string text)
    {
        query = text ?? "";
        var n = cards.Sum(c => c.ApplyFilter(query));
        noMatch.Visible = !string.IsNullOrWhiteSpace(query) && n == 0;
        DoLayoutPage();
        return n;
    }

    public void DoLayoutPage()
    {
        if (laying || cards.Count == 0 && !noMatch.Visible && Width == 0) return;
        laying = true;
        SuspendLayout();
        try
        {
            for (var attempt = 0; attempt < 2; attempt++)
            {
                var margin = SettingsMetrics.Space(5, this);
                var gap = SettingsMetrics.Space(4, this);
                var width = Math.Max(120, ClientSize.Width - margin * 2);
                var y = margin;
                foreach (var c in cards)
                {
                    if (!c.Visible) continue;
                    c.Left = margin; c.Top = y;
                    y += c.LayoutFor(width) + gap;
                }
                if (noMatch.Visible) { noMatch.SetBounds(margin, margin, width, SettingsMetrics.MinRowHeight(this) * 2); y = noMatch.Bottom + gap; }
                var total = y - gap + margin;
                AutoScrollMinSize = new Size(0, total);
                if (ClientSize.Width - margin * 2 == width) break; // a vertical scroll bar appeared and changed the width: lay out once more
            }
        }
        finally { ResumeLayout(false); laying = false; }
    }

    protected override void OnSizeChanged(EventArgs e) { base.OnSizeChanged(e); DoLayoutPage(); }
    protected override void OnFontChanged(EventArgs e) { base.OnFontChanged(e); DoLayoutPage(); }
    protected override void OnDpiChangedAfterParent(EventArgs e) { base.OnDpiChangedAfterParent(e); DoLayoutPage(); }

    protected override void Dispose(bool disposing)
    {
        if (disposing) live?.Dispose();
        base.Dispose(disposing);
    }
}

/// <summary>A search box for a <see cref="SettingsPage"/> (waits 200 ms after the last key, so typing never lags).</summary>
public class SettingsSearchBox : TextBox
{
    private readonly System.Windows.Forms.Timer debounce = new() { Interval = 200 };
    private SettingsPage? page;

    public SettingsSearchBox()
    {
        BorderStyle = BorderStyle.FixedSingle;
        PlaceholderText = OpsisStrings.T("ui.searchPlaceholder");
        AccessibleName = PlaceholderText;   // the placeholder is painted text, which a screen reader does not read as the name
        debounce.Tick += (_, _) => { debounce.Stop(); page?.ApplyFilter(Text); };
    }

    public SettingsPage? Page { get => page; set => page = value; }

    protected override void OnTextChanged(EventArgs e) { base.OnTextChanged(e); debounce.Stop(); debounce.Start(); }

    protected override void Dispose(bool disposing)
    {
        if (disposing) { debounce.Stop(); debounce.Dispose(); }
        base.Dispose(disposing);
    }
}

/// <summary>"UI scale / text size" (100 / 125 / 150 %): scales the fonts of a window; the layout components follow because they measure their text.</summary>
public static class UiScale
{
    private sealed class Memory { public string Family = ""; public float Size; public FontStyle Style; public Font? Ours; }
    private static readonly ConditionalWeakTable<Control, Memory> Bases = new();

    public static readonly int[] Presets = { 100, 125, 150 };

    /// <summary>Scales the fonts under <paramref name="root"/> to <paramref name="percent"/> of their original size (80..200). Calling it again scales from the ORIGINAL size, never compounding.</summary>
    public static void Apply(Control root, int percent)
    {
        var factor = Math.Clamp(percent, 80, 200) / 100f;
        root.SuspendLayout();
        try { Walk(root, factor, true); }
        finally { root.ResumeLayout(true); }
    }

    private static void Walk(Control c, float factor, bool isRoot)
    {
        var explicitFont = isRoot || c.Parent is null || !c.Font.Equals(c.Parent.Font) || Bases.TryGetValue(c, out _);
        if (explicitFont)
        {
            if (!Bases.TryGetValue(c, out var m))
            {
                m = new Memory { Family = c.Font.FontFamily.Name, Size = c.Font.Size, Style = c.Font.Style };
                Bases.Add(c, m);
            }
            var next = new Font(m.Family, m.Size * factor, m.Style);
            var old = m.Ours;
            c.Font = next;
            m.Ours = next;
            old?.Dispose();
        }
        foreach (Control child in c.Controls) Walk(child, factor, false);
    }
}

/// <summary>Where a window was, per screen.</summary>
public sealed class WindowPlacement
{
    public string Screen { get; set; } = "";
    public int X { get; set; }
    public int Y { get; set; }
    public int Width { get; set; }
    public int Height { get; set; }
    public bool Maximized { get; set; }
}

/// <summary>Size and position of a window remembered PER SCREEN; a missing screen or an off-screen position falls back to a safe place.</summary>
public sealed class WindowMemoryData
{
    public Dictionary<string, WindowPlacement> ByScreen { get; set; } = new();
    public string LastScreen { get; set; } = "";
}

public static class WindowMemory
{
    public static void Capture(Form form, WindowMemoryData data)
    {
        var screen = Screen.FromControl(form);
        var bounds = form.WindowState == FormWindowState.Normal ? form.Bounds : form.RestoreBounds;
        data.ByScreen[screen.DeviceName] = new WindowPlacement { Screen = screen.DeviceName, X = bounds.X, Y = bounds.Y, Width = bounds.Width, Height = bounds.Height, Maximized = form.WindowState == FormWindowState.Maximized };
        data.LastScreen = screen.DeviceName;
    }

    public static void Restore(Form form, WindowMemoryData data, Size minimum = default)
    {
        var areas = Screen.AllScreens.Select(s => (s.DeviceName, s.WorkingArea)).ToArray();
        var fit = Fit(data, areas, minimum);
        if (fit is null) return;
        form.StartPosition = FormStartPosition.Manual;
        form.Bounds = fit.Value.Bounds;
        if (fit.Value.Maximized) form.WindowState = FormWindowState.Maximized;
    }

    /// <summary>
    /// Pure rule: the placement of the last screen if that screen still exists, else of any known screen that exists, else null (let Windows place it).
    /// The size is limited to the working area (at least <paramref name="minimum"/>) and the position is moved so the title bar is reachable.
    /// </summary>
    public static (Rectangle Bounds, bool Maximized)? Fit(WindowMemoryData data, (string Device, Rectangle Area)[] screens, Size minimum = default)
    {
        WindowPlacement? p = null;
        Rectangle area = default;
        foreach (var name in new[] { data.LastScreen }.Concat(data.ByScreen.Keys))
        {
            if (name is null || !data.ByScreen.TryGetValue(name, out var cand)) continue;
            var s = screens.FirstOrDefault(x => x.Device == name);
            if (s.Device is null) continue;
            p = cand; area = s.Area; break;
        }
        if (p is null || p.Width <= 0 || p.Height <= 0) return null;
        var w = Math.Min(Math.Max(p.Width, minimum.Width), area.Width);
        var h = Math.Min(Math.Max(p.Height, minimum.Height), area.Height);
        var x = Math.Clamp(p.X, area.Left, Math.Max(area.Left, area.Right - w));
        var y = Math.Clamp(p.Y, area.Top, Math.Max(area.Top, area.Bottom - h));
        return (new Rectangle(x, y, w, h), p.Maximized);
    }
}
