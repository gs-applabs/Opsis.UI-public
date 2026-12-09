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
        set { selected = value; Invalidate(); }
    }

    private void UpdateAccessible()
    {
        AccessibleName = Text;
        AccessibleDescription = string.Join(". ", new[] { subtitle, status }.Where(s => s.Length > 0));
    }

    protected override void OnTextChanged(EventArgs e) { base.OnTextChanged(e); UpdateAccessible(); }

    protected override void OnKeyDown(KeyEventArgs e)
    {
        base.OnKeyDown(e);
        if (e.KeyCode is Keys.Enter or Keys.Space)
        {
            OnClick(EventArgs.Empty);
            e.Handled = true;
            e.SuppressKeyPress = true;
        }
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        var t = OpsisTheme.Current;
        var g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.Clear(Parent?.BackColor ?? t.Background);
        if (Width <= 3 || Height <= 3) return;

        var scale = DeviceDpi / 96f;
        var pad = (int)Math.Round(10 * scale);
        var bounds = new Rectangle(1, 1, Width - 3, Height - 3);
        using (var path = FlatDraw.Rounded(bounds, FlatDraw.Radius(10, scale)))
        using (var border = new Pen(selected || Focused ? t.Accent : t.Border, selected || Focused ? 2f : 1f))
        {
            FlatDraw.FillSurface(g, path, bounds, t.Surface);
            g.DrawPath(border, path);
            FlatDraw.GlassRim(g, path, bounds);
        }

        var imageBottom = Math.Max(pad + 1, Height - (int)Math.Round(70 * scale));
        var imageRect = new Rectangle(pad, pad, Math.Max(1, Width - 2 * pad), Math.Max(1, imageBottom - pad));
        using (var backing = new SolidBrush(t.Background)) g.FillRectangle(backing, imageRect);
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
            TextRenderer.DrawText(g, Text, titleFont, titleRect, t.Text, flags);

        var subtitleRect = new Rectangle(pad, titleRect.Bottom, Math.Max(1, Width - 2 * pad), (int)(18 * scale));
        TextRenderer.DrawText(g, subtitle, Font, subtitleRect, t.TextMuted, flags);

        if (status.Length > 0)
        {
            var marker = new Rectangle(pad, Math.Max(pad, imageBottom - (int)(24 * scale)),
                Math.Min(imageRect.Width, (int)Math.Round(105 * scale)), (int)Math.Round(18 * scale));
            using var bg = new SolidBrush(t.Surface);
            g.FillRectangle(bg, marker);
            TextRenderer.DrawText(g, status, Font, marker, t.Accent, flags);
        }
        if (Focused) FlatDraw.FocusRing(g, new Rectangle(1, 1, Width - 3, Height - 3), FlatDraw.Radius(10, scale));
        base.OnPaint(e);
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing) live.Dispose();
        base.Dispose(disposing);
    }
}
