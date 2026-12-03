namespace Opsis.UI;

/// <summary>
/// Theme-aware notification panel for warnings, source failures, pending actions and important news.
/// No modal UI, timers or subscriptions to an external service. The host decides when it is displayed.
/// </summary>
public sealed class OpsisNoticeBanner : Panel
{
    private readonly Label headingLabel = new() { AutoSize = false, AutoEllipsis = true, TextAlign = ContentAlignment.MiddleLeft };
    private readonly Label messageLabel = new() { AutoSize = false, AutoEllipsis = true, TextAlign = ContentAlignment.TopLeft };
    private readonly FlatButton action = new() { AutoSize = false, Visible = false };
    private readonly FlatButton dismiss = new() { AutoSize = false, Text = "×" };
    private readonly IDisposable live;
    private Font? headingFont;
    private string heading = "";
    private string message = "";
    private string actionText = "";
    private bool canDismiss = true;
    private StatusSeverity severity;

    public OpsisNoticeBanner()
    {
        SetStyle(ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
        Size = new Size(460, 94);
        MinimumSize = new Size(160, 64);
        Controls.AddRange(new Control[] { headingLabel, messageLabel, action, dismiss });
        AccessibleRole = AccessibleRole.Alert;
        dismiss.AccessibleName = OpsisStrings.T("ui.close");
        action.Click += (_, _) => ActionRequested?.Invoke(this, EventArgs.Empty);
        dismiss.Click += (_, _) => Dismiss();
        live = OpsisLive.Bind(this, ApplyTheme);
        LayoutChildren();
    }

    public event EventHandler? ActionRequested;
    public event EventHandler? Dismissed;

    public string Heading
    {
        get => heading;
        set { heading = value ?? ""; headingLabel.Text = heading; UpdateAccessibility(); Invalidate(); }
    }

    public string Message
    {
        get => message;
        set { message = value ?? ""; messageLabel.Text = message; UpdateAccessibility(); Invalidate(); }
    }

    /// <summary>The optional right-hand action; empty means that no action button is displayed.</summary>
    public string ActionText
    {
        get => actionText;
        set
        {
            actionText = value ?? "";
            action.Text = actionText;
            action.AccessibleName = actionText;
            LayoutChildren();
        }
    }

    public StatusSeverity Severity
    {
        get => severity;
        set { severity = value; Invalidate(); }
    }

    public bool CanDismiss
    {
        get => canDismiss;
        set { canDismiss = value; LayoutChildren(); }
    }

    public void Dismiss()
    {
        if (!canDismiss || !Visible) return;
        Visible = false;
        Dismissed?.Invoke(this, EventArgs.Empty);
    }

    private void UpdateAccessibility()
    {
        AccessibleName = heading;
        AccessibleDescription = message;
    }

    private void ApplyTheme()
    {
        var t = OpsisTheme.Current;
        BackColor = t.Surface;
        headingLabel.BackColor = t.Surface;
        headingLabel.ForeColor = t.Text;
        messageLabel.BackColor = t.Surface;
        messageLabel.ForeColor = t.TextMuted;
        dismiss.AccessibleName = OpsisStrings.T("ui.close");
        UpdateHeadingFont();
        LayoutChildren();
        Invalidate();
    }

    private void UpdateHeadingFont()
    {
        var old = headingFont;
        headingFont = new Font(Font, FontStyle.Bold);
        headingLabel.Font = headingFont;
        messageLabel.Font = Font;
        old?.Dispose();
    }

    private void LayoutChildren()
    {
        if (IsDisposed) return;
        var scale = DeviceDpi / 96f;
        var margin = (int)Math.Round(14 * scale);
        var gap = (int)Math.Round(7 * scale);
        var buttonHeight = Math.Max(26, (int)Math.Round(30 * scale));
        var dismissWidth = canDismiss ? buttonHeight : 0;
        var actionWidth = actionText.Length == 0 ? 0 : Math.Min((int)Math.Round(150 * scale),
            Math.Max((int)Math.Round(68 * scale),
                TextRenderer.MeasureText(actionText, action.Font).Width + (int)Math.Round(16 * scale)));
        var maxActionsWidth = Math.Max(0, Width - 2 * margin - (int)Math.Round(100 * scale));
        if (dismissWidth + actionWidth + (actionWidth > 0 && canDismiss ? gap : 0) > maxActionsWidth)
            actionWidth = 0; // narrow widths: keep heading readable; the host can expose the action separately

        action.Visible = actionWidth > 0;
        dismiss.Visible = canDismiss;
        var rightButtons = dismissWidth + actionWidth + (actionWidth > 0 && canDismiss ? gap : 0);
        var rtl = RightToLeft == RightToLeft.Yes;
        var textX = rtl ? margin + rightButtons + (rightButtons > 0 ? gap : 0) : margin;
        var textWidth = Math.Max(1, Width - margin * 2 - rightButtons - (rightButtons > 0 ? gap : 0));
        var titleH = Math.Max(22, (int)Math.Round(24 * scale));
        headingLabel.SetBounds(textX, gap, textWidth, titleH);
        messageLabel.SetBounds(textX, gap + titleH, textWidth, Math.Max(1, Height - gap * 2 - titleH));
        headingLabel.TextAlign = rtl ? ContentAlignment.MiddleRight : ContentAlignment.MiddleLeft;
        messageLabel.TextAlign = rtl ? ContentAlignment.TopRight : ContentAlignment.TopLeft;

        var bx = rtl ? margin : Width - margin - rightButtons;
        if (actionWidth > 0)
        {
            action.SetBounds(bx, (Height - buttonHeight) / 2, actionWidth, buttonHeight);
            bx += actionWidth + (canDismiss ? gap : 0);
        }
        if (canDismiss)
            dismiss.SetBounds(bx, (Height - buttonHeight) / 2, dismissWidth, buttonHeight);
    }

    protected override void OnSizeChanged(EventArgs e) { base.OnSizeChanged(e); LayoutChildren(); }
    protected override void OnRightToLeftChanged(EventArgs e) { base.OnRightToLeftChanged(e); LayoutChildren(); }
    protected override void OnFontChanged(EventArgs e)
    {
        base.OnFontChanged(e);
        if (headingLabel is not null) { UpdateHeadingFont(); LayoutChildren(); }
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        base.OnPaint(e);
        var t = OpsisTheme.Current;
        var color = SystemInformation.HighContrast ? t.Text : severity switch
        {
            StatusSeverity.Success => Color.FromArgb(72, 190, 120),
            StatusSeverity.Warning => Color.FromArgb(240, 170, 50),
            StatusSeverity.Error => Color.FromArgb(235, 90, 90),
            _ => t.Accent
        };
        using var edge = new SolidBrush(color);
        using var frame = new Pen(t.Border);
        var line = Math.Max(3, (int)Math.Round(4 * DeviceDpi / 96f));
        e.Graphics.FillRectangle(edge, RightToLeft == RightToLeft.Yes ? Width - line : 0, 0, line, Height);
        e.Graphics.DrawRectangle(frame, 0, 0, Math.Max(0, Width - 1), Math.Max(0, Height - 1));
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing) { live.Dispose(); headingFont?.Dispose(); }
        base.Dispose(disposing);
    }
}
