using System.Drawing.Drawing2D;

namespace Opsis.UI;

/// <summary>Optional non-blocking startup view. Host owns timing, branding and startup work.
/// No taskbar entry, no forced topmost state, no fake progress, no dedicated animation timer.
/// Create, update and dispose on the same UI thread.</summary>
public sealed class OpsisSplash : Form
{
    private readonly Tween entrance = new();
    private readonly IDisposable live;
    private readonly Image? mark;
    private readonly string heading;
    private readonly string version;
    private string status = "";
    private double? progress;
    private bool started;

    /// <param name="appName">Application display name.</param>
    /// <param name="version">Version label supplied by the host.</param>
    /// <param name="logo">Optional borrowed image; caller retains ownership.</param>
    public OpsisSplash(string appName, string version, Image? logo = null)
    {
        heading = appName ?? "";
        this.version = version ?? "";
        mark = logo;
        Text = heading;
        AccessibleName = heading;
        FormBorderStyle = FormBorderStyle.None;
        ShowInTaskbar = false;
        StartPosition = FormStartPosition.CenterScreen;
        AutoScaleMode = AutoScaleMode.Dpi;
        ClientSize = new Size(480, 240);
        SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint |
            ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
        entrance.Changed = Invalidate;
        entrance.Snap(1);
        live = OpsisLive.Bind(this, () => { BackColor = OpsisTheme.Current.Background; Invalidate(); }, language: false);
    }

    protected override bool ShowWithoutActivation => true;
    public double? Progress => progress;
    public string Status => status;

    /// <summary>Fraction 0..1; null or non-finite means no percentage available.</summary>
    public void Report(string? message, double? fraction = null)
    {
        if (IsDisposed || Disposing) return;
        status = message ?? "";
        progress = fraction is double value && double.IsFinite(value) ? Math.Clamp(value, 0, 1) : null;
        AccessibleDescription = status + (progress is double p ? $" ({p:P0})" : "");
        Invalidate();
    }

    protected override void OnShown(EventArgs e)
    {
        base.OnShown(e);
        if (started) return;
        started = true;
        if (OpsisMotion.Enabled && FlatDraw.Glass != null)
        {
            entrance.Snap(0);
            entrance.To(1, 500);
        }
    }

    protected override void OnVisibleChanged(EventArgs e)
    {
        base.OnVisibleChanged(e);
        if (!Visible) entrance?.Snap(1);
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        var g = e.Graphics;
        var t = OpsisTheme.Current;
        bool hc = OpsisTokens.HighContrast;
        var back = hc ? SystemColors.Window : t.Background;
        var text = hc ? SystemColors.WindowText : t.Text;
        var muted = hc ? text : t.TextMuted;
        var accent = hc ? SystemColors.Highlight : t.Accent;
        g.Clear(back);
        if (Width < 40 || Height < 40) return;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        var scale = DeviceDpi / 96f;
        int P(int v) => Math.Max(1, (int)Math.Round(v * scale));
        var rect = new Rectangle(P(8), P(8), Math.Max(1, Width - P(16)), Math.Max(1, Height - P(16)));
        using var path = FlatDraw.Rounded(rect, FlatDraw.Radius(P(14), scale));
        FlatDraw.FillSurface(g, path, rect, hc ? back : t.Surface);
        using (var pen = new Pen(hc ? text : t.Border)) g.DrawPath(pen, path);
        FlatDraw.GlassRim(g, path, rect);
        int pad = P(24), left = pad;
        if (mark is { Width: > 0, Height: > 0 })
        {
            int box = Math.Min(P(78), Math.Max(1, Height / 3));
            double fit = Math.Min((double)box / mark.Width, (double)box / mark.Height);
            int w = Math.Max(1, (int)(mark.Width * fit)), h = Math.Max(1, (int)(mark.Height * fit));
            g.DrawImage(mark, new Rectangle(pad + (box-w)/2, pad + (box-h)/2, w, h));
            left += box + P(12);
        }
        var flags = TextFormatFlags.NoPrefix | TextFormatFlags.EndEllipsis | TextFormatFlags.VerticalCenter;
        using var titleFont = new Font(Font.FontFamily, 21, FontStyle.Bold);
        TextRenderer.DrawText(g, heading, titleFont, new Rectangle(left, pad, Math.Max(1, Width-left-pad), P(48)), text, flags);
        TextRenderer.DrawText(g, version, Font, new Rectangle(left, pad+P(48), Math.Max(1, Width-left-pad), P(24)), muted, flags);
        var line = new Rectangle(pad, Height-P(32), Math.Max(1, Width-2*pad), P(4));
        using (var track = new SolidBrush(hc ? SystemColors.Control : t.Background)) g.FillRectangle(track, line);
        if (progress is double p)
        {
            using var fill = new SolidBrush(accent);
            g.FillRectangle(fill, line.X, line.Y, (int)(line.Width*p), line.Height);
        }
        var statusBounds = new Rectangle(pad, line.Y-P(42), line.Width, P(32));
        TextRenderer.DrawText(g, status, Font, statusBounds, muted, flags);
        if (FlatDraw.Glass is { Gloss: > 0 } && entrance.Running && !hc)
        {
            // One short edge highlight, never a continuous startup animation.
            int x = rect.Left + (int)((rect.Width-1)*entrance.Value);
            using var glow = new Pen(Color.FromArgb(125, accent));
            g.DrawLine(glow, rect.Left, rect.Top+P(2), x, rect.Top+P(2));
        }
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing) { entrance.Stop(); live?.Dispose(); }
        base.Dispose(disposing);
    }
}
