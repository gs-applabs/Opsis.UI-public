using System.Drawing.Drawing2D;

namespace Opsis.UI;

/// <summary>The vector glyphs (no emoji, no font): the GearWin HeaderGlyphIcon set re-drawn for WinForms, plus the dialog icons.</summary>
public enum GlyphKind { Monitor, Disk, SignalBars, Battery, Shield, Gear, Info, Warning, Error, Question, Check }

public static class Glyphs
{
    /// <summary>Draws a glyph into a square. Outline icons use a 1.5 px (at 20 px) stroke in <paramref name="color"/>; the grid is 20 x 20 like the GearWin canvas.</summary>
    public static void Draw(Graphics g, GlyphKind kind, Rectangle bounds, Color color)
    {
        var state = g.Save();
        g.SmoothingMode = SmoothingMode.AntiAlias;
        var size = Math.Min(bounds.Width, bounds.Height);
        var k = size / 20f;
        g.TranslateTransform(bounds.X + (bounds.Width - size) / 2f, bounds.Y + (bounds.Height - size) / 2f);
        g.ScaleTransform(k, k);
        using var pen = new Pen(color, 1.5f) { LineJoin = LineJoin.Round, StartCap = LineCap.Round, EndCap = LineCap.Round };
        using var fill = new SolidBrush(color);
        switch (kind)
        {
            case GlyphKind.Monitor:
                g.DrawPath(pen, Round(2, 3, 16, 10, 1.5f));
                g.FillRectangle(fill, 8, 13, 4, 2);
                g.FillPath(fill, Round(6, 15.2f, 8, 1.6f, 0.8f));
                break;
            case GlyphKind.Disk:
                g.DrawPath(pen, Round(2, 4, 16, 12, 5f));
                g.DrawLine(pen, 2, 10, 18, 10);
                g.FillEllipse(fill, 13.5f, 6.5f, 2.4f, 2.4f);
                break;
            case GlyphKind.SignalBars:
                g.FillPath(fill, Round(3, 12, 3, 4, 1));
                g.FillPath(fill, Round(8.5f, 8, 3, 8, 1));
                g.FillPath(fill, Round(14, 4, 3, 12, 1));
                break;
            case GlyphKind.Battery:
                g.DrawPath(pen, Round(2, 6, 15, 8, 2));
                g.FillPath(fill, Round(17.3f, 9, 1.8f, 2, 0.6f));
                break;
            case GlyphKind.Shield:
                g.DrawPolygon(pen, new[] { new PointF(10, 2.5f), new PointF(17, 5), new PointF(17, 10), new PointF(10, 17.5f), new PointF(3, 10), new PointF(3, 5) });
                g.DrawLines(pen, new[] { new PointF(7, 9.5f), new PointF(9.2f, 11.7f), new PointF(13, 7.5f) });
                break;
            case GlyphKind.Gear:
                g.DrawEllipse(pen, 6.5f, 6.5f, 7, 7);
                for (var i = 0; i < 8; i++)
                {
                    var a = i * Math.PI / 4;
                    g.DrawLine(pen, (float)(10 + Math.Cos(a) * 5.6), (float)(10 + Math.Sin(a) * 5.6), (float)(10 + Math.Cos(a) * 8), (float)(10 + Math.Sin(a) * 8));
                }
                break;
            case GlyphKind.Info:
                g.DrawEllipse(pen, 2, 2, 16, 16);
                g.FillEllipse(fill, 9f, 5.2f, 2f, 2f);
                g.DrawLine(pen, 10, 9, 10, 14.5f);
                break;
            case GlyphKind.Warning:
                g.DrawPolygon(pen, new[] { new PointF(10, 2.5f), new PointF(18, 16.5f), new PointF(2, 16.5f) });
                g.DrawLine(pen, 10, 7.5f, 10, 11.5f);
                g.FillEllipse(fill, 9f, 13f, 2f, 2f);
                break;
            case GlyphKind.Error:
                g.DrawEllipse(pen, 2, 2, 16, 16);
                g.DrawLine(pen, 7, 7, 13, 13);
                g.DrawLine(pen, 13, 7, 7, 13);
                break;
            case GlyphKind.Question:
                g.DrawEllipse(pen, 2, 2, 16, 16);
                g.DrawArc(pen, 7.2f, 5.5f, 5.6f, 5.2f, 180, 200);
                g.DrawLine(pen, 10, 10.4f, 10, 12);
                g.FillEllipse(fill, 9f, 13.2f, 2f, 2f);
                break;
            case GlyphKind.Check:
                g.DrawLines(pen, new[] { new PointF(4, 10.5f), new PointF(8.2f, 14.5f), new PointF(16, 5.5f) });
                break;
        }
        g.Restore(state);
    }

    private static GraphicsPath Round(float x, float y, float w, float h, float r)
    {
        var d = Math.Min(Math.Min(w, h), r * 2);
        var p = new GraphicsPath();
        p.AddArc(x, y, d, d, 180, 90);
        p.AddArc(x + w - d, y, d, d, 270, 90);
        p.AddArc(x + w - d, y + h - d, d, d, 0, 90);
        p.AddArc(x, y + h - d, d, d, 90, 90);
        p.CloseFigure();
        return p;
    }

    /// <summary>The colour of a dialog glyph: Error red, Warning orange, the rest the accent (as ThemedMessageBox of GearWin).</summary>
    public static Color DialogColor(GlyphKind kind, IOpsisTheme t) => kind switch
    {
        GlyphKind.Error => OpsisTokens.Danger(t),
        GlyphKind.Warning => OpsisTokens.Warning(t),
        GlyphKind.Check => OpsisTokens.Success(t),
        _ => t.Accent
    };
}

/// <summary>A themed glyph in a control; the colour follows the accent unless <see cref="Tint"/> is set.</summary>
public class GlyphIcon : Control, IScaledControl
{
    private GlyphKind kind;
    private Color? tint;

    public GlyphIcon()
    {
        SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.SupportsTransparentBackColor | ControlStyles.ResizeRedraw, true);
        TabStop = false;
        Size = new Size(20, 20);
        SetStyle(ControlStyles.Selectable, false);
        OpsisLive.Bind(this, Invalidate, language: false, runNow: false);
    }

    public virtual float ScaleFactor => DeviceDpi / 96f;

    public GlyphKind Kind { get => kind; set { kind = value; Invalidate(); } }

    /// <summary>A fixed colour; null = the theme accent.</summary>
    public Color? Tint { get => tint; set { tint = value; Invalidate(); } }

    protected override void OnPaint(PaintEventArgs e)
    {
        e.Graphics.Clear(FlatDraw.Backdrop(this));
        Glyphs.Draw(e.Graphics, kind, ClientRectangle, tint ?? OpsisTheme.Current.Accent);
    }
}
