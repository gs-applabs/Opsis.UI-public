using System.Drawing.Drawing2D;

namespace Opsis.UI;

/// <summary>
/// A settings row in the Windows 11 style: the label (and an optional one-sentence <see cref="Description"/> under it) on the left, an optional
/// small <see cref="Badge"/> (for example "restart needed"), and an on/off switch at the right end. It is a <see cref="FlatCheckBox"/> underneath,
/// so <c>Checked</c>, <c>CheckedChanged</c>, Space and the focus handling are the same; only the drawing and the size differ.
/// Mirrors for right-to-left (switch on the left) and scales with the monitor DPI.
/// </summary>
public class FlatToggle : FlatCheckBox
{
    private string description = "";
    private string badge = "";
    private int rowWidth = 520;

    public FlatToggle()
    {
        ThreeState = false;
        Margin = new Padding(0, 2, 0, 2);
    }

    /// <summary>One short sentence in a smaller, muted font under the label.</summary>
    public string Description
    {
        get => description;
        set { if (description == value) return; description = value ?? ""; Height = GetPreferredSize(new Size(Width, 0)).Height; Invalidate(); }
    }

    /// <summary>A small tag before the switch, e.g. "Restart needed". Empty = none.</summary>
    public string Badge
    {
        get => badge;
        set { if (badge == value) return; badge = value ?? ""; Height = GetPreferredSize(new Size(Width, 0)).Height; Invalidate(); }
    }

    /// <summary>Width of the whole row (label area + switch), in 96-DPI pixels.</summary>
    public int RowWidth
    {
        get => rowWidth;
        set { rowWidth = Math.Max(160, value); Size = GetPreferredSize(Size.Empty); Invalidate(); }
    }

    private Font CreateDescriptionFont() => new(Font.FontFamily, Math.Max(7.5f, Font.Size - 1f));

    private Size SwitchSize => new((int)Math.Round(40 * ScaleFactor), (int)Math.Round(20 * ScaleFactor));

    private int EdgeInset => Math.Max(4, (int)Math.Round(4 * ScaleFactor));
    private int ColumnGap => Math.Max(4, (int)Math.Round(8 * ScaleFactor));

    // Keep the text, badge and switch inside the same width budget at layout and paint time.
    private (int TextWidth, int BadgeWidth) Columns(int width)
    {
        var available = Math.Max(0, width - SwitchSize.Width - EdgeInset - ColumnGap);
        var badgeWidth = Math.Min(BadgeWidth, Math.Max(0, (available - ColumnGap) / 2));
        var textWidth = Math.Max(0, available - (badgeWidth > 0 ? badgeWidth + ColumnGap : 0));
        return (textWidth, badgeWidth);
    }

    private int BadgeWidth
    {
        get
        {
            if (badge.Length == 0) return 0;
            using var small = CreateDescriptionFont(); // 0.3.1: το Font δεν διαρρέει πια (GDI handle) σε κάθε layout
            return TextRenderer.MeasureText(badge, small).Width + (int)Math.Round(14 * ScaleFactor);
        }
    }

    public override Size GetPreferredSize(Size proposedSize)
    {
        var width = (int)Math.Round(RowWidth * ScaleFactor);
        if (proposedSize.Width > 0) width = Math.Min(width, proposedSize.Width);
        var (textWidth, badgeWidth) = Columns(width);
        var height = 0;
        using var small = CreateDescriptionFont();
        if (textWidth > 0)
        {
            var label = TextRenderer.MeasureText(Text, Font, new Size(textWidth, 0), TextFormatFlags.WordBreak | TextFormatFlags.NoPrefix);
            height = label.Height;
            if (description.Length > 0)
                height += TextRenderer.MeasureText(description, small, new Size(textWidth, 0), TextFormatFlags.WordBreak | TextFormatFlags.NoPrefix).Height + 2;
        }
        if (badgeWidth > 0) height = Math.Max(height, small.Height + 4);
        return new Size(width, Math.Max((int)Math.Round(40 * ScaleFactor), height + (int)Math.Round(14 * ScaleFactor)));
    }

    /// <summary>The rectangle of the switch (at the left edge in right-to-left layouts).</summary>
    public Rectangle SwitchBounds
    {
        get
        {
            var s = SwitchSize;
            var ring = EdgeInset;
            var height = Math.Min(s.Height, Math.Min(Math.Max(0, Height - 2 * ring), Math.Max(0, Width - 2 * ring) / 2));
            if (height < 3) return Rectangle.Empty;
            var width = Math.Min(s.Width, 2 * height);
            var x = RightToLeft == RightToLeft.Yes ? ring : Width - width - ring;
            return new Rectangle(x, (Height - height) / 2, width, height);
        }
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        var t = OpsisTheme.Current;
        var g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        var highContrast = OpsisTokens.HighContrast;
        if (highContrast) g.Clear(SystemColors.Window);
        else FlatDraw.ClearBackdrop(g, this);
        var rtl = RightToLeft == RightToLeft.Yes;
        var sw = SwitchBounds;
        if (sw.IsEmpty) return;
        var selected = CheckState == CheckState.Checked;
        var mixed = CheckState == CheckState.Indeterminate;
        var foreground = highContrast ? (Enabled ? SystemColors.WindowText : SystemColors.GrayText) : (Enabled ? t.Text : t.TextMuted);
        var muted = highContrast ? foreground : t.TextMuted;
        var selectedFill = highContrast ? (Enabled ? SystemColors.Highlight : SystemColors.GrayText) : (Enabled ? t.Accent : t.TextMuted);

        // the switch: a pill, accent when on, with a round knob
        using (var pill = FlatDraw.Rounded(sw, sw.Height / 2))
        {
            if (selected)
            {
                using var on = new SolidBrush(selectedFill);
                g.FillPath(on, pill);
            }
            else
            {
                if (Enabled && !highContrast) FlatDraw.FillSurface(g, pill, sw, t.Surface);
                else { using var off = new SolidBrush(highContrast ? SystemColors.Window : t.Surface); g.FillPath(off, pill); }
                using var pen = new Pen(highContrast ? foreground : (Enabled ? t.TextMuted : t.Border), Math.Max(1.5f, 1.5f * ScaleFactor));
                g.DrawPath(pen, pill);
            }
            if (Enabled && !highContrast) FlatDraw.GlassRim(g, pill, sw);
        }
        var pad = Math.Min(Math.Max(3, (int)Math.Round(4 * ScaleFactor)), (sw.Height - 1) / 2);
        var knob = sw.Height - pad * 2;
        var knobX = mixed ? sw.Left + (sw.Width - knob) / 2 : selected == !rtl ? sw.Right - pad - knob : sw.Left + pad;
        var knobColor = highContrast
            ? selected ? (Enabled ? SystemColors.HighlightText : SystemColors.Window) : foreground
            : selected ? FlatDraw.ReadableForeground(t.OnAccent, selectedFill) : (Enabled ? t.TextMuted : t.Border);
        using (var knobBrush = new SolidBrush(knobColor))
            g.FillEllipse(knobBrush, knobX, sw.Top + pad, knob, knob);
        if (Focused && ShowFocusCues)
            FlatDraw.FocusRing(g, Rectangle.Inflate(sw, 3, 3), (sw.Height + 6) / 2,
                highContrast ? foreground : t.Accent, Math.Max(2f, 2f * ScaleFactor));

        // label, description, badge
        var (textWidth, bw) = Columns(Width);
        var textX = rtl ? Width - textWidth : 0;
        var flags = TextFormatFlags.WordBreak | TextFormatFlags.NoPrefix | TextFormatFlags.Top | TextFormatFlags.PreserveGraphicsClipping | (rtl ? TextFormatFlags.RightToLeft | TextFormatFlags.Right : TextFormatFlags.Left);
        using var small = CreateDescriptionFont();
        if (textWidth > 0)
        {
            var label = TextRenderer.MeasureText(Text, Font, new Size(textWidth, 0), TextFormatFlags.WordBreak | TextFormatFlags.NoPrefix);
            var descHeight = description.Length == 0 ? 0 : TextRenderer.MeasureText(description, small, new Size(textWidth, 0), TextFormatFlags.WordBreak | TextFormatFlags.NoPrefix).Height + 2;
            var top = Math.Max(0, (Height - label.Height - descHeight) / 2);
            var saved = g.Save();
            try
            {
                g.IntersectClip(new Rectangle(textX, 0, textWidth, Height));
                TextRenderer.DrawText(g, Text, Font, new Rectangle(textX, top, textWidth, label.Height + 2), foreground, flags);
                if (description.Length > 0)
                    TextRenderer.DrawText(g, description, small, new Rectangle(textX, top + label.Height + 2, textWidth, descHeight), muted, flags);
            }
            finally { g.Restore(saved); }
        }
        if (bw > 0)
        {
            var bh = small.Height + 4;
            var bx = rtl ? sw.Right + ColumnGap : sw.Left - ColumnGap - bw;
            var rect = new Rectangle(bx, (Height - bh) / 2, bw, bh);
            using var path = FlatDraw.Rounded(rect, bh / 2);
            var badgeFill = highContrast ? SystemColors.Window : FlatDraw.Blend(t.Surface, t.Accent, .18);
            using var fill = new SolidBrush(badgeFill);
            g.FillPath(fill, path);
            if (highContrast) { using var outline = new Pen(foreground); g.DrawPath(outline, path); }
            var saved = g.Save();
            try
            {
                g.IntersectClip(rect);
                TextRenderer.DrawText(g, badge, small, rect, highContrast ? foreground : FlatDraw.ReadableForeground(t.Accent, badgeFill),
                    TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine |
                    TextFormatFlags.EndEllipsis | TextFormatFlags.PreserveGraphicsClipping | (rtl ? TextFormatFlags.RightToLeft : TextFormatFlags.Left));
            }
            finally { g.Restore(saved); }
        }
    }
}
