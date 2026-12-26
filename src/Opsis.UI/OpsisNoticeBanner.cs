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
        bool contrast = OpsisTokens.HighContrast;
        var surface = contrast ? SystemColors.Window : t.Surface;
        BackColor = surface;
        headingLabel.BackColor = surface;
        headingLabel.ForeColor = contrast ? SystemColors.WindowText : FlatDraw.ReadableForeground(t.Text, surface);
        messageLabel.BackColor = surface;
        messageLabel.ForeColor = contrast ? SystemColors.WindowText : FlatDraw.ReadableForeground(t.TextMuted, surface);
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
        if (IsDisposed || Disposing || headingLabel is null || messageLabel is null || action is null || dismiss is null) return;
        var scale = DeviceDpi / 96f;
        int margin = Math.Min((int)Math.Round(14 * scale), ClientSize.Width / 4);
        int gap = Math.Max(1, (int)Math.Round(7 * scale));
        int available = Math.Max(0, ClientSize.Width - 2 * margin);
        int buttonHeight = Math.Min(Math.Max(26, (int)Math.Round(30 * scale)), Math.Max(0, ClientSize.Height - 2 * gap));
        int dismissWidth = canDismiss ? Math.Min(buttonHeight, available) : 0;
        int actionWidth = actionText.Length == 0 ? 0 : Math.Min((int)Math.Round(150 * scale),
            Math.Max((int)Math.Round(68 * scale), TextRenderer.MeasureText(actionText, action.Font).Width + (int)Math.Round(16 * scale)));
        int between = actionWidth > 0 && dismissWidth > 0 ? gap : 0;
        actionWidth = Math.Min(actionWidth, Math.Max(0, available - dismissWidth - between));
        if (actionWidth == 0) between = 0;
        int buttonsWidth = dismissWidth + actionWidth + between;
        // Never silently remove a configured action at narrow widths.
        // Instead move the buttons below the text and bound them to the host.
        bool footer = buttonsWidth > 0 && available - buttonsWidth - gap < (int)Math.Round(100 * scale);
        var rtl = RightToLeft == RightToLeft.Yes;
        int textX = rtl && !footer && buttonsWidth > 0 ? margin + buttonsWidth + gap : margin;
        int textWidth = Math.Max(0, available - (!footer && buttonsWidth > 0 ? buttonsWidth + gap : 0));
        int textBottom = Math.Max(gap, ClientSize.Height - gap - (footer ? buttonHeight + gap : 0));
        int titleH = Math.Min(Math.Max(22, (int)Math.Round(24 * scale)), Math.Max(0, textBottom - gap));
        headingLabel.SetBounds(textX, gap, textWidth, titleH);
        messageLabel.SetBounds(textX, gap + titleH, textWidth, Math.Max(0, textBottom - gap - titleH));
        headingLabel.TextAlign = rtl ? ContentAlignment.MiddleRight : ContentAlignment.MiddleLeft;
        messageLabel.TextAlign = rtl ? ContentAlignment.TopRight : ContentAlignment.TopLeft;

        action.Visible = actionWidth > 0 && buttonHeight > 0;
        dismiss.Visible = dismissWidth > 0 && buttonHeight > 0;
        int bx = rtl ? margin : ClientSize.Width - margin - buttonsWidth;
        int by = footer ? Math.Max(0, ClientSize.Height - gap - buttonHeight) : (ClientSize.Height - buttonHeight) / 2;
        if (actionWidth > 0)
        {
            action.SetBounds(bx, by, actionWidth, buttonHeight);
            bx += actionWidth + between;
        }
        if (dismissWidth > 0) dismiss.SetBounds(bx, by, dismissWidth, buttonHeight);
    }

    protected override void OnDpiChangedAfterParent(EventArgs e)
    {
        base.OnDpiChangedAfterParent(e);
        LayoutChildren();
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
        var color = OpsisTokens.HighContrast ? SystemColors.WindowText : severity switch
        {
            StatusSeverity.Success => Color.FromArgb(72, 190, 120),
            StatusSeverity.Warning => Color.FromArgb(240, 170, 50),
            StatusSeverity.Error => Color.FromArgb(235, 90, 90),
            _ => t.Accent
        };
        using var edge = new SolidBrush(color);
        using var frame = new Pen(OpsisTokens.HighContrast ? SystemColors.WindowText : t.Border);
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
