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
        set { if (description == value) return; description = value ?? ""; Size = GetPreferredSize(Size.Empty); Invalidate(); }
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
            var ring = EdgeInset;          // room for the focus ring: it used to be cut off at the right edge of the row
            var x = RightToLeft == RightToLeft.Yes ? ring : Width - s.Width - ring;
            return new Rectangle(x, (Height - s.Height) / 2, s.Width, s.Height);
        }
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        var t = OpsisTheme.Current;
        var g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        FlatDraw.ClearBackdrop(g, this);
        var rtl = RightToLeft == RightToLeft.Yes;
        var sw = SwitchBounds;

        // the switch: a pill, accent when on, with a round knob
        using (var pill = FlatDraw.Rounded(sw, sw.Height / 2))
        {
            if (Checked)
            {
                using var on = new SolidBrush(Enabled ? t.Accent : t.TextMuted);
                g.FillPath(on, pill);
            }
            else
            {
                if (Enabled) FlatDraw.FillSurface(g, pill, sw, t.Surface);
                else { using var off = new SolidBrush(t.Surface); g.FillPath(off, pill); }
                using var pen = new Pen(Enabled ? t.TextMuted : t.Border, Math.Max(1.5f, 1.5f * ScaleFactor));
                g.DrawPath(pen, pill);
            }
            if (Enabled) FlatDraw.GlassRim(g, pill, sw);
        }
        var pad = Math.Max(3, (int)Math.Round(4 * ScaleFactor));
        var knob = sw.Height - pad * 2;
        var knobX = Checked == !rtl ? sw.Right - pad - knob : sw.Left + pad;
        using (var knobBrush = new SolidBrush(Checked ? t.OnAccent : (Enabled ? t.TextMuted : t.Border)))
            g.FillEllipse(knobBrush, knobX, sw.Top + pad, knob, knob);
        if (Focused && ShowFocusCues) FlatDraw.FocusRing(g, Rectangle.Inflate(sw, 3, 3), (sw.Height + 6) / 2);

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
                TextRenderer.DrawText(g, Text, Font, new Rectangle(textX, top, textWidth, label.Height + 2), Enabled ? t.Text : t.TextMuted, flags);
                if (description.Length > 0)
                    TextRenderer.DrawText(g, description, small, new Rectangle(textX, top + label.Height + 2, textWidth, descHeight), t.TextMuted, flags);
            }
            finally { g.Restore(saved); }
        }
        if (bw > 0)
        {
            var bh = small.Height + 4;
            var bx = rtl ? sw.Right + ColumnGap : sw.Left - ColumnGap - bw;
            var rect = new Rectangle(bx, (Height - bh) / 2, bw, bh);
            using var path = FlatDraw.Rounded(rect, bh / 2);
            using var fill = new SolidBrush(FlatDraw.Blend(t.Surface, t.Accent, .18));
            g.FillPath(fill, path);
            var saved = g.Save();
            try
            {
                g.IntersectClip(rect);
                TextRenderer.DrawText(g, badge, small, rect, FlatDraw.ReadableForeground(t.Accent, FlatDraw.Blend(t.Surface, t.Accent, .18)),
                    TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine |
                    TextFormatFlags.EndEllipsis | TextFormatFlags.PreserveGraphicsClipping | (rtl ? TextFormatFlags.RightToLeft : TextFormatFlags.Left));
            }
            finally { g.Restore(saved); }
        }
    }
}
