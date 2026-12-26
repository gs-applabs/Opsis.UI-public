using System.Drawing.Drawing2D;

namespace Opsis.UI;

/// <summary>Whether a metric should be presented as increasing, decreasing or neutral. No business meaning is implied.</summary>
public enum MetricDirection { Neutral, Up, Down }

/// <summary>
/// Bounded, allocation-light plotting geometry shared by dashboards (market data, system health, feeds).
/// The input is normalised to the supplied rectangle without retaining any graphics resources.
/// </summary>
public static class MetricSparkline
{
    public const int MaximumSamples = 120;

    public static PointF[] BuildPoints(IReadOnlyList<double> samples, RectangleF bounds)
    {
        ArgumentNullException.ThrowIfNull(samples);
        if (!float.IsFinite(bounds.X) || !float.IsFinite(bounds.Y) ||
            !float.IsFinite(bounds.Width) || !float.IsFinite(bounds.Height) ||
            !float.IsFinite(bounds.Right) || !float.IsFinite(bounds.Bottom) ||
            bounds.Width <= 0 || bounds.Height <= 0) return Array.Empty<PointF>();

        // Treat invalid telemetry as missing, not as a coordinate to pass to GDI+.
        var first = Math.Max(0, samples.Count - MaximumSamples);
        var clean = new List<double>(Math.Min(samples.Count, MaximumSamples));
        for (var i = first; i < samples.Count; i++)
            if (double.IsFinite(samples[i])) clean.Add(samples[i]);

        if (clean.Count == 0) return Array.Empty<PointF>();
        var min = clean.Min();
        var max = clean.Max();
        var range = max - min;
        var flat = min == max;
        var finiteRange = double.IsFinite(range);
        var points = new PointF[clean.Count];

        for (var i = 0; i < clean.Count; i++)
        {
            // Scale only when subtraction overflows; preserve subnormal changes.
            var proportion = flat ? 0.5 : finiteRange
                ? (clean[i] - min) / range
                : (clean[i] / 2 - min / 2) / (max / 2 - min / 2);
            proportion = Math.Clamp(proportion, 0.0, 1.0);
            double fraction = clean.Count == 1 ? .5 : i / (double)(clean.Count - 1);
            points[i] = new PointF((float)(bounds.Left + fraction * bounds.Width),
                (float)(bounds.Y + (1 - proportion) * bounds.Height));
        }
        return points;
    }
}

/// <summary>
/// Compact, non-interactive metric card with an optional sparkline.
/// Uses the current Opsis.UI theme at paint time, follows DPI and RTL, and owns no timers.
/// Call <see cref="SetSamples"/> with fresh snapshots, not a live enumerable.
/// </summary>
public sealed class OpsisMetricCard : Control
{
    private readonly IDisposable live;
    private string heading = "";
    private string valueText = "";
    private string detail = "";
    private double[] samples = Array.Empty<double>();
    private MetricDirection direction;

    public OpsisMetricCard()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint |
                 ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
        Size = new Size(260, 120);
        AccessibleRole = AccessibleRole.StaticText;
        live = OpsisLive.Bind(this, Invalidate, language: false);
    }

    public string Heading
    {
        get => heading;
        set { heading = value ?? ""; UpdateAccessibility(); Invalidate(); }
    }

    public string ValueText
    {
        get => valueText;
        set { valueText = value ?? ""; UpdateAccessibility(); Invalidate(); }
    }

    public string Detail
    {
        get => detail;
        set { detail = value ?? ""; UpdateAccessibility(); Invalidate(); }
    }

    public MetricDirection Direction
    {
        get => direction;
        set { direction = value; Invalidate(); }
    }

    public int SampleCount => samples.Length;

    /// <summary>Stores only the last 120 finite values, independent of the producer's collection size.</summary>
    public void SetSamples(IEnumerable<double>? values)
    {
        if (values is null) { samples = Array.Empty<double>(); Invalidate(); return; }
        var last = new Queue<double>(MetricSparkline.MaximumSamples);
        foreach (var sample in values)
        {
            if (!double.IsFinite(sample)) continue;
            if (last.Count == MetricSparkline.MaximumSamples) last.Dequeue();
            last.Enqueue(sample);
        }
        samples = last.ToArray();
        Invalidate();
    }

    private void UpdateAccessibility()
    {
        AccessibleName = heading;
        AccessibleDescription = string.Join(". ", new[] { valueText, detail }.Where(s => s.Length != 0));
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        var t = OpsisTheme.Current;
        var g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        bool contrast = OpsisTokens.HighContrast;
        var foreground = contrast ? SystemColors.WindowText : t.Text;
        var surface = contrast ? SystemColors.Window : t.Surface;
        var muted = contrast ? foreground : FlatDraw.ReadableForeground(t.TextMuted, surface);
        g.Clear(contrast ? SystemColors.Window : Parent?.BackColor ?? t.Background);
        if (Width < 4 || Height < 4) return;

        var cardBounds = new Rectangle(0, 0, Width - 1, Height - 1);
        using (var shape = FlatDraw.Rounded(cardBounds, FlatDraw.Radius(10, DeviceDpi / 96f)))
        using (var border = new Pen(contrast ? foreground : t.Border))
        {
            if (contrast) { using var fill = new SolidBrush(surface); g.FillPath(fill, shape); }
            else FlatDraw.FillSurface(g, shape, cardBounds, surface);
            g.DrawPath(border, shape);
            if (!contrast) FlatDraw.GlassRim(g, shape, cardBounds);
        }

        var scale = DeviceDpi / 96f;
        var inset = (int)Math.Round(14 * scale);
        var titleH = (int)Math.Round(24 * scale);
        var valueH = (int)Math.Round(38 * scale);
        var width = Math.Max(1, Width - 2 * inset);
        var rtl = RightToLeft == RightToLeft.Yes;
        var flags = TextFormatFlags.NoPrefix | TextFormatFlags.EndEllipsis | TextFormatFlags.VerticalCenter |
                    (rtl ? TextFormatFlags.RightToLeft | TextFormatFlags.Right : TextFormatFlags.Left);
        var headingRect = new Rectangle(inset, inset / 2, width, titleH);
        TextRenderer.DrawText(g, heading, Font, headingRect, muted, flags);

        var graphWidth = samples.Length > 0 && width >= 180 ? (int)(width * 0.36) : 0;
        var textWidth = graphWidth == 0 ? width : width - graphWidth - inset / 2;
        var textX = rtl && graphWidth > 0 ? inset + graphWidth + inset / 2 : inset;
        using (var valueFont = new Font(Font.FontFamily, Font.Size + 6f, FontStyle.Bold))
        {
            var valueRect = new Rectangle(textX, headingRect.Bottom + 1, Math.Max(1, textWidth), valueH);
            TextRenderer.DrawText(g, valueText, valueFont, valueRect, foreground, flags);
        }

        var detailY = headingRect.Bottom + valueH + 1;
        if (detailY < Height - inset / 2)
            TextRenderer.DrawText(g, detail, Font,
                new Rectangle(textX, detailY, Math.Max(1, textWidth), Math.Max(1, Height - detailY - inset / 2)),
                muted, flags);

        if (graphWidth > 0)
        {
            var graphX = rtl ? inset : Width - inset - graphWidth;
            var bounds = new RectangleF(graphX, headingRect.Bottom + 7 * scale, graphWidth,
                Math.Max(1, Height - headingRect.Bottom - 2 * inset));
            var pts = MetricSparkline.BuildPoints(samples, bounds);
            var color = contrast ? SystemColors.WindowText : direction switch
            {
                MetricDirection.Up => t.IsDark ? Color.FromArgb(88, 215, 154) : Color.FromArgb(0, 125, 75),
                MetricDirection.Down => t.IsDark ? Color.FromArgb(240, 120, 120) : Color.FromArgb(175, 40, 45),
                _ => t.Accent
            };
            using var pen = new Pen(color, Math.Max(1.5f, 2f * scale)) { LineJoin = LineJoin.Round };
            if (pts.Length > 1) g.DrawLines(pen, pts);
            if (pts.Length > 0)
            {
                using var dot = new SolidBrush(color);
                var last = pts[^1];
                var r = Math.Max(2, 2.5f * scale);
                g.FillEllipse(dot, last.X - r, last.Y - r, r * 2, r * 2);
            }
        }
        base.OnPaint(e);
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing) live.Dispose();
        base.Dispose(disposing);
    }
}
