using System.Drawing.Drawing2D;

namespace Opsis.UI;

/// <summary>
/// Reusable cover/artwork tile for books, history, media libraries and news thumbnails.
/// The caller owns <see cref="Artwork"/> (the control never disposes an externally supplied image).
/// Keyboard focus and Enter/Space activate the tile just like a button.
/// </summary>
public sealed class OpsisMediaTile : Control
{
    private readonly IDisposable live;
    private Image? artwork;
    private string subtitle = "";
    private string status = "";
    private bool selected;

    public OpsisMediaTile()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint |
                 ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw |
                 ControlStyles.Selectable, true);
        TabStop = true;
        Cursor = Cursors.Hand;
        Size = new Size(178, 222);
        AccessibleRole = AccessibleRole.PushButton;
        live = OpsisLive.Bind(this, Invalidate, language: false);
    }

    /// <summary>The image is borrowed; ownership remains with the caller.</summary>
    public Image? Artwork
    {
        get => artwork;
        set { artwork = value; Invalidate(); }
    }

    public string Subtitle
    {
        get => subtitle;
        set { subtitle = value ?? ""; UpdateAccessible(); Invalidate(); }
    }

    /// <summary>Optional status such as "LIVE", "OFFLINE" or a publication date.</summary>
    public string Status
    {
        get => status;
        set { status = value ?? ""; UpdateAccessible(); Invalidate(); }
    }

    public bool Selected
    {
        get => selected;
        set
        {
            if (selected == value) return;
            selected = value;
            Invalidate();
            AccessibilityNotifyClients(AccessibleEvents.StateChange, -1);
        }
    }

    private void UpdateAccessible()
    {
        AccessibleName = Text;
        AccessibleDescription = string.Join(". ", new[] { subtitle, status }.Where(s => s.Length > 0));
    }

    protected override void OnTextChanged(EventArgs e) { base.OnTextChanged(e); UpdateAccessible(); }

    private bool CanActivate => !IsDisposed && !Disposing && Enabled && Visible;

    protected override bool IsInputKey(Keys keyData) =>
        (keyData & Keys.KeyCode) is Keys.Enter or Keys.Space || base.IsInputKey(keyData);

    protected override void OnKeyDown(KeyEventArgs e)
    {
        base.OnKeyDown(e);
        if (e.Handled || !CanActivate || e.Modifiers != Keys.None ||
            e.KeyCode is not (Keys.Enter or Keys.Space)) return;
        e.Handled = true;
        e.SuppressKeyPress = true;
        OnClick(EventArgs.Empty);
    }

    protected override void OnGotFocus(EventArgs e) { base.OnGotFocus(e); Invalidate(); }
    protected override void OnLostFocus(EventArgs e) { base.OnLostFocus(e); Invalidate(); }
    protected override AccessibleObject CreateAccessibilityInstance() => new TileAccessibleObject(this);

    private sealed class TileAccessibleObject(OpsisMediaTile tile) : ControlAccessibleObject(tile)
    {
        public override string DefaultAction => OpsisStrings.T("ui.open");
        public override AccessibleStates State => base.State | AccessibleStates.Selectable |
            (tile.Selected ? AccessibleStates.Selected : AccessibleStates.None);
        public override void DoDefaultAction()
        {
            if (tile.CanActivate) tile.OnClick(EventArgs.Empty);
        }
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        var t = OpsisTheme.Current;
        var g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        bool contrast = OpsisTokens.HighContrast;
        var background = contrast ? SystemColors.Window : t.Background;
        var surface = contrast ? SystemColors.Window : t.Surface;
        var foreground = contrast ? (Enabled ? SystemColors.WindowText : SystemColors.GrayText) : t.Text;
        var muted = contrast ? foreground : FlatDraw.ReadableForeground(t.TextMuted, surface);
        var accent = contrast ? (Enabled ? SystemColors.Highlight : SystemColors.GrayText) : t.Accent;
        g.Clear(contrast ? background : Parent?.BackColor ?? background);
        if (Width <= 3 || Height <= 3) return;

        var scale = DeviceDpi / 96f;
        var pad = (int)Math.Round(10 * scale);
        var bounds = new Rectangle(1, 1, Width - 3, Height - 3);
        using (var path = FlatDraw.Rounded(bounds, FlatDraw.Radius(10, scale)))
        using (var border = new Pen(selected || Focused ? accent : contrast ? foreground : t.Border, selected || Focused ? 2f : 1f))
        {
            if (contrast) { using var fill = new SolidBrush(surface); g.FillPath(fill, path); }
            else FlatDraw.FillSurface(g, path, bounds, surface);
            g.DrawPath(border, path);
            if (!contrast) FlatDraw.GlassRim(g, path, bounds);
        }

        if (Width <= 2 * pad || Height <= 2 * pad) { base.OnPaint(e); return; }
        var imageBottom = Math.Min(Height - pad, Math.Max(pad + 1, Height - (int)Math.Round(70 * scale)));
        var imageRect = new Rectangle(pad, pad, Math.Max(1, Width - 2 * pad), Math.Max(1, imageBottom - pad));
        using (var backing = new SolidBrush(background)) g.FillRectangle(backing, imageRect);
        if (artwork is { Width: > 0, Height: > 0 })
        {
            var ratio = Math.Min((double)imageRect.Width / artwork.Width, (double)imageRect.Height / artwork.Height);
            var w = Math.Max(1, (int)Math.Round(artwork.Width * ratio));
            var h = Math.Max(1, (int)Math.Round(artwork.Height * ratio));
            var target = new Rectangle(imageRect.X + (imageRect.Width - w) / 2, imageRect.Y + (imageRect.Height - h) / 2, w, h);
            g.InterpolationMode = InterpolationMode.HighQualityBicubic;
            g.DrawImage(artwork, target);
        }

        var rtl = RightToLeft == RightToLeft.Yes;
        var flags = TextFormatFlags.NoPrefix | TextFormatFlags.EndEllipsis |
                    (rtl ? TextFormatFlags.RightToLeft | TextFormatFlags.Right : TextFormatFlags.Left);
        var titleRect = new Rectangle(pad, imageBottom + (int)(5 * scale), Math.Max(1, Width - 2 * pad), (int)(26 * scale));
        using (var titleFont = new Font(Font, FontStyle.Bold))
            TextRenderer.DrawText(g, Text, titleFont, titleRect, foreground, flags);

        var subtitleRect = new Rectangle(pad, titleRect.Bottom, Math.Max(1, Width - 2 * pad), (int)(18 * scale));
        TextRenderer.DrawText(g, subtitle, Font, subtitleRect, muted, flags);

        if (status.Length > 0)
        {
            int markerWidth = Math.Min(imageRect.Width, (int)Math.Round(105 * scale));
            int markerHeight = Math.Min(imageRect.Height, (int)Math.Round(18 * scale));
            var marker = new Rectangle(rtl ? imageRect.Right - markerWidth : pad,
                Math.Max(pad, imageBottom - (int)(24 * scale)), markerWidth, markerHeight);
            using var bg = new SolidBrush(surface);
            g.FillRectangle(bg, marker);
            TextRenderer.DrawText(g, status, Font, marker,
                contrast ? foreground : FlatDraw.ReadableForeground(accent, surface), flags);
        }
        if (Focused && ShowFocusCues) FlatDraw.FocusRing(g, bounds, FlatDraw.Radius(10, scale), contrast ? foreground : accent, Math.Max(2f, 2f * scale));
        base.OnPaint(e);
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing) live.Dispose();
        base.Dispose(disposing);
    }
}
