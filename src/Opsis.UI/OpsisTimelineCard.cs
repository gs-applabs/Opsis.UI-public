using System.Drawing.Drawing2D;

namespace Opsis.UI;

/// <summary>
/// One read-only timeline entry for a historical event, news event or system incident.
/// Draws a theme-aware node and connecting rail without external UI dependencies.
/// The host controls event order, paging and virtualisation.
/// </summary>
public sealed class OpsisTimelineCard : Control
{
    private readonly IDisposable live;
    private string timeLabel = "";
    private string heading = "";
    private string description = "";
    private bool highlighted;

    public OpsisTimelineCard()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint |
                 ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
        Size = new Size(360, 94);
        MinimumSize = new Size(130, 54);
        AccessibleRole = AccessibleRole.StaticText;
        live = OpsisLive.Bind(this, Invalidate, language: false);
    }

    public string TimeLabel
    {
        get => timeLabel;
        set { timeLabel = value ?? ""; UpdateAccessibility(); Invalidate(); }
    }

    public string Heading
    {
        get => heading;
        set { heading = value ?? ""; UpdateAccessibility(); Invalidate(); }
    }

    public string DescriptionText
    {
        get => description;
        set { description = value ?? ""; UpdateAccessibility(); Invalidate(); }
    }

    public bool Highlighted
    {
        get => highlighted;
        set { highlighted = value; Invalidate(); }
    }

    private void UpdateAccessibility()
    {
        AccessibleName = heading;
        AccessibleDescription = string.Join(". ", new[] { timeLabel, description }.Where(x => x.Length > 0));
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        var t = OpsisTheme.Current;
        var g = e.Graphics;
        g.Clear(Parent?.BackColor ?? t.Background);
        g.SmoothingMode = SmoothingMode.AntiAlias;
        var scale = DeviceDpi / 96f;
        var rtl = RightToLeft == RightToLeft.Yes;
        var railX = rtl ? Width - (int)Math.Round(17 * scale) : (int)Math.Round(17 * scale);
        var dotY = (int)Math.Round(22 * scale);
        using (var line = new Pen(t.Border, Math.Max(1, 2 * scale)))
            g.DrawLine(line, railX, 0, railX, Height);
        var color = highlighted ? t.Accent : t.TextMuted;
        var r = Math.Max(3, (int)Math.Round(5 * scale));
        using (var dot = new SolidBrush(color))
            g.FillEllipse(dot, railX - r, dotY - r, 2 * r, 2 * r);

        var inset = (int)Math.Round(35 * scale);
        var x = rtl ? (int)Math.Round(10 * scale) : inset;
        var width = Math.Max(1, Width - inset - (int)Math.Round(10 * scale));
        var flags = TextFormatFlags.NoPrefix | TextFormatFlags.EndEllipsis |
                    (rtl ? TextFormatFlags.RightToLeft | TextFormatFlags.Right : TextFormatFlags.Left);
        var timeRect = new Rectangle(x, (int)(3 * scale), width, (int)(17 * scale));
        TextRenderer.DrawText(g, timeLabel, Font, timeRect, color, flags);
        using (var bold = new Font(Font, FontStyle.Bold))
        {
            var headRect = new Rectangle(x, timeRect.Bottom + 2, width, (int)(24 * scale));
            TextRenderer.DrawText(g, heading, bold, headRect, t.Text, flags);
            var descriptionRect = new Rectangle(x, headRect.Bottom, width, Math.Max(1, Height - headRect.Bottom - 3));
            TextRenderer.DrawText(g, description, Font, descriptionRect, t.TextMuted,
                flags | TextFormatFlags.WordBreak);
        }
        base.OnPaint(e);
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing) live.Dispose();
        base.Dispose(disposing);
    }
}
