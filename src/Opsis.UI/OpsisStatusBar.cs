using System.Drawing.Drawing2D;

namespace Opsis.UI;

public enum StatusSeverity { Info, Success, Warning, Error }

/// <summary>
/// The status bar of the Opsis family (plan 0B.6), one component instead of one per app: a left message (a permanent text plus
/// transient messages that fall back to it), and right-aligned segments (CPU, RAM, version, network ...) keyed by id.
/// Reads <see cref="OpsisTheme"/> at paint time (live theme), follows RTL, scales with DPI, owns and disposes its timer.
/// </summary>
public class OpsisStatusBar : Control
{
    private readonly Dictionary<string, string> segments = new();
    private readonly List<string> order = new();
    private readonly System.Windows.Forms.Timer revert = new();
    private string baseText = "";
    private string? transient;
    private StatusSeverity severity;
    private StatusSeverity baseSeverity;

    public OpsisStatusBar()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
        Dock = DockStyle.Bottom;
        Font = new Font("Segoe UI", 9f);
        Height = 26;
        revert.Tick += (_, _) => ClearMessage();
        OpsisTheme.Changed += OnThemeChanged;
    }

    public virtual float ScaleFactor => DeviceDpi / 96f;

    /// <summary>The permanent text shown when no transient message is active.</summary>
    public string Status
    {
        get => baseText;
        set { baseText = value ?? ""; baseSeverity = StatusSeverity.Info; Invalidate(); }
    }

    /// <summary>The text on screen now (transient message or the permanent text).</summary>
    public string CurrentText => transient ?? baseText;

    public StatusSeverity CurrentSeverity => transient is null ? baseSeverity : severity;

    /// <summary>Shows a message for <paramref name="milliseconds"/>, then returns to <see cref="Status"/>. A new message replaces the previous one; 0 keeps it until <see cref="ClearMessage"/>.</summary>
    public void ShowMessage(string text, StatusSeverity level = StatusSeverity.Info, int milliseconds = 4000)
    {
        revert.Stop();
        transient = text ?? "";
        severity = level;
        if (milliseconds > 0) { revert.Interval = milliseconds; revert.Start(); }
        Invalidate();
    }

    public void ClearMessage()
    {
        revert.Stop();
        transient = null;
        Invalidate();
    }

    /// <summary>Sets (or, with null/empty, removes) a right-hand segment. Segments keep the order in which they were first added.</summary>
    public void SetSegment(string id, string? text)
    {
        if (string.IsNullOrEmpty(text))
        {
            if (segments.Remove(id)) order.Remove(id);
        }
        else
        {
            if (!segments.ContainsKey(id)) order.Add(id);
            segments[id] = text;
        }
        Invalidate();
    }

    public IReadOnlyList<KeyValuePair<string, string>> Segments => order.Select(id => new KeyValuePair<string, string>(id, segments[id])).ToList();

    private void OnThemeChanged()
    {
        if (IsDisposed) return;
        if (InvokeRequired) { try { BeginInvoke(new Action(Invalidate)); } catch (InvalidOperationException) { } }
        else Invalidate();
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        var t = OpsisTheme.Current;
        var g = e.Graphics;
        g.Clear(t.Surface);
        using (var line = new Pen(t.Border)) g.DrawLine(line, 0, 0, Width, 0);
        var rtl = RightToLeft == RightToLeft.Yes;
        var pad = (int)Math.Round(10 * ScaleFactor);
        var flags = TextFormatFlags.VerticalCenter | TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine | TextFormatFlags.EndEllipsis;

        // Right-hand segments first (they have a fixed width), the message gets what is left.
        var edge = rtl ? pad : Width - pad;
        var segmentsWidth = 0;
        foreach (var id in order)
        {
            var text = segments[id];
            var w = TextRenderer.MeasureText(text, Font, Size.Empty, TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine).Width + pad;
            var x = rtl ? edge : edge - w;
            TextRenderer.DrawText(g, text, Font, new Rectangle(x, 1, w, Height - 1), t.TextMuted, flags | (rtl ? TextFormatFlags.Left : TextFormatFlags.Right));
            edge = rtl ? edge + w : edge - w;
            segmentsWidth += w;
        }

        var color = CurrentSeverity switch
        {
            StatusSeverity.Success => Color.FromArgb(72, 190, 120),
            StatusSeverity.Warning => Color.FromArgb(240, 170, 50),
            StatusSeverity.Error => Color.FromArgb(235, 90, 90),
            _ => t.Text
        };
        var left = rtl ? pad + segmentsWidth : pad;
        var width = Math.Max(0, Width - pad * 2 - segmentsWidth);
        TextRenderer.DrawText(g, CurrentText, Font, new Rectangle(left, 1, width, Height - 1), color, flags | (rtl ? TextFormatFlags.Right : TextFormatFlags.Left));
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing)
        {
            OpsisTheme.Changed -= OnThemeChanged;
            revert.Stop();
            revert.Dispose();
        }
        base.Dispose(disposing);
    }
}
