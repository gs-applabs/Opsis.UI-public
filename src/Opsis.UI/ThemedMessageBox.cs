namespace Opsis.UI;

/// <summary>
/// The themed replacement of <c>MessageBox.Show</c> (GearWin ThemedMessageBox, same call shape: text, caption, buttons, icon -> <see cref="DialogResult"/>).
/// Background, text and buttons follow <see cref="OpsisTheme"/>; the icon is a vector glyph (no emoji); the default button is the primary one; Esc = No / Cancel / OK;
/// RTL mirrors the layout; sizes scale with DPI. Button texts come from <see cref="OpsisStrings"/> (ui.ok, ui.yes, ui.no, ui.cancel).
/// </summary>
public static class ThemedMessageBox
{
    public static DialogResult Show(string text) => Show(null, text, "", MessageBoxButtons.OK, MessageBoxIcon.None);
    public static DialogResult Show(string text, string caption) => Show(null, text, caption, MessageBoxButtons.OK, MessageBoxIcon.None);
    public static DialogResult Show(string text, string caption, MessageBoxButtons buttons) => Show(null, text, caption, buttons, MessageBoxIcon.None);
    public static DialogResult Show(string text, string caption, MessageBoxButtons buttons, MessageBoxIcon icon) => Show(null, text, caption, buttons, icon);

    public static DialogResult Show(IWin32Window? owner, string text, string caption, MessageBoxButtons buttons, MessageBoxIcon icon, bool destructive = false)
    {
        using var form = Create(text, caption, buttons, icon, destructive);
        return owner == null ? form.ShowDialog() : form.ShowDialog(owner);
    }

    /// <summary>Builds the dialog without showing it (tests and the gallery). <paramref name="destructive"/> makes the confirming button Danger red.</summary>
    public static ThemedMessageBoxForm Create(string text, string caption, MessageBoxButtons buttons, MessageBoxIcon icon, bool destructive = false)
        => new(text, caption, buttons, icon, destructive);
}

public sealed class ThemedMessageBoxForm : Form, IScaledControl
{
    private readonly GlyphIcon glyph = new();
    private readonly Label message = new() { AutoSize = false, UseMnemonic = false };
    private readonly List<FlatButton> buttons = new();
    private readonly bool hasIcon;
    private readonly IDisposable live;
    private float? scaleOverride;

    internal ThemedMessageBoxForm(string text, string caption, MessageBoxButtons kind, MessageBoxIcon icon, bool destructive)
    {
        Text = caption;
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MinimizeBox = MaximizeBox = false;
        ShowInTaskbar = false;
        StartPosition = FormStartPosition.CenterParent;
        Font = new Font("Segoe UI", OpsisTokens.FontBody * 0.75f);
        AutoScaleMode = AutoScaleMode.None;
        message.Text = text;
        var g = icon switch
        {
            MessageBoxIcon.Error => (GlyphKind?)GlyphKind.Error,
            MessageBoxIcon.Warning => GlyphKind.Warning,
            MessageBoxIcon.Question => GlyphKind.Question,
            MessageBoxIcon.Information => GlyphKind.Info,
            _ => null
        };
        hasIcon = g != null;
        if (g != null) { glyph.Kind = g.Value; glyph.Tint = Glyphs.DialogColor(g.Value, OpsisTheme.Current); Controls.Add(glyph); }
        Controls.Add(message);

        void Add(string key, DialogResult result, bool primary)
        {
            var b = new FlatButton { Text = OpsisStrings.T(key), DialogResult = result, AutoSize = false, Margin = Padding.Empty };
            if (primary) b.Kind = destructive ? ButtonKind.Danger : ButtonKind.Primary;
            buttons.Add(b); Controls.Add(b);
        }
        switch (kind)
        {
            case MessageBoxButtons.YesNo: Add("ui.no", DialogResult.No, false); Add("ui.yes", DialogResult.Yes, true); CancelButton = buttons[0]; break;
            case MessageBoxButtons.YesNoCancel: Add("ui.cancel", DialogResult.Cancel, false); Add("ui.no", DialogResult.No, false); Add("ui.yes", DialogResult.Yes, true); CancelButton = buttons[0]; break;
            case MessageBoxButtons.OKCancel: Add("ui.cancel", DialogResult.Cancel, false); Add("ui.ok", DialogResult.OK, true); CancelButton = buttons[0]; break;
            default: Add("ui.ok", DialogResult.OK, true); CancelButton = buttons[0]; break;
        }
        AcceptButton = buttons[^1];
        live = OpsisLive.Bind(this, ApplyTheme, language: false);
    }

    public float ScaleFactor => scaleOverride ?? DeviceDpi / 96f;

    /// <summary>Tests: pretend another DPI factor.</summary>
    public void UseScale(float s) { scaleOverride = s; DoLayout(); }

    public IReadOnlyList<FlatButton> Buttons => buttons;
    public Label MessageLabel => message;
    public GlyphIcon? Glyph => hasIcon ? glyph : null;

    private void ApplyTheme()
    {
        var t = OpsisTheme.Current;
        BackColor = t.Background;
        message.ForeColor = t.Text; message.BackColor = t.Background;
        if (hasIcon) glyph.Tint = Glyphs.DialogColor(glyph.Kind, t);
        foreach (var b in buttons) b.Invalidate();
    }

    protected override void OnHandleCreated(EventArgs e) { base.OnHandleCreated(e); DoLayout(); }
    protected override void OnDpiChanged(DpiChangedEventArgs e) { base.OnDpiChanged(e); DoLayout(); }
    protected override void OnShown(EventArgs e) { base.OnShown(e); if (AcceptButton is FlatButton b) b.Focus(); }

    protected override void OnRightToLeftChanged(EventArgs e) { base.OnRightToLeftChanged(e); RightToLeftLayout = RightToLeft == RightToLeft.Yes; DoLayout(); }

    /// <summary>Width 440 (GearWin), margin 24, icon 26, message max width 340, buttons min 90 x 32 with 8 gap, right aligned (left in RTL).</summary>
    public void DoLayout()
    {
        var s = ScaleFactor;
        int P(int v) => OpsisTokens.Px(v, s);
        var rtl = RightToLeft == RightToLeft.Yes;
        var margin = P(OpsisTokens.SpaceXl);
        var clientW = P(440);
        var iconW = hasIcon ? P(26) + P(16) : 0;
        var textW = Math.Min(P(340), clientW - margin * 2 - iconW);
        message.Font = Font;
        var measured = TextRenderer.MeasureText(message.Text, Font, new Size(textW, 0), TextFormatFlags.WordBreak | TextFormatFlags.NoPrefix);
        var textH = Math.Max(measured.Height + P(2), hasIcon ? P(26) : 0);
        var btnH = P(OpsisTokens.ControlHeight);
        foreach (var b in buttons) b.Size = new Size(Math.Max(P(90), TextRenderer.MeasureText(b.Text, b.Font).Width + P(32)), btnH);
        var rowW = buttons.Sum(b => b.Width) + P(OpsisTokens.SpaceS) * (buttons.Count - 1);
        clientW = Math.Max(clientW, rowW + margin * 2);
        var clientH = margin + textH + P(22) + btnH + margin;
        ClientSize = new Size(clientW, clientH);

        var top = margin;
        if (hasIcon) { glyph.Size = new Size(P(26), P(26)); glyph.Location = new Point(rtl ? clientW - margin - P(26) : margin, top); }
        message.Size = new Size(textW, textH);
        message.Location = new Point(rtl ? clientW - margin - iconW - textW : margin + iconW, top);
        message.TextAlign = rtl ? ContentAlignment.MiddleRight : ContentAlignment.MiddleLeft;
        message.RightToLeft = RightToLeft;

        // tab order and visual order: the primary button is the last of the list; it sits at the far end (right; left in RTL)
        var x = rtl ? margin : clientW - margin - rowW;
        var y = top + textH + P(22);
        var ordered = rtl ? Enumerable.Reverse(buttons) : buttons;
        foreach (var b in ordered) { b.Location = new Point(x, y); x += b.Width + P(OpsisTokens.SpaceS); }
        ApplyTheme();
    }

    protected override void Dispose(bool disposing) { if (disposing) live.Dispose(); base.Dispose(disposing); }
}
