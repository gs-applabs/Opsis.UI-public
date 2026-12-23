using System.Drawing.Drawing2D;

namespace Opsis.UI;

/// <summary>Shared drawing helpers of the flat controls.</summary>
public static class FlatDraw
{
    /// <summary>The keyboard focus ring (2 px accent outline just inside the bounds).</summary>
    public static void FocusRing(Graphics g, Rectangle bounds, int radius) =>
        FocusRing(g, bounds, radius, OpsisTheme.Current.Accent, 2f);

    /// <summary>Focus on a colored surface must differ from that actual surface.</summary>
    internal static void FocusRing(Graphics g, Rectangle bounds, int radius, Color color, float thickness)
    {
        var r = Rectangle.Inflate(bounds, -1, -1);
        using var path = Rounded(r, radius);
        using var pen = new Pen(color, thickness);
        g.DrawPath(pen, path);
    }

    /// <summary>Preserves the preferred foreground when it meets the requested contrast; otherwise selects black or white.</summary>
    public static Color ReadableForeground(Color preferred, Color surface, double minimum = 4.5)
    {
        if (Contrast.Ratio(preferred, surface) >= minimum) return preferred;
        return Contrast.Ratio(Color.Black, surface) >= Contrast.Ratio(Color.White, surface) ? Color.Black : Color.White;
    }

    public static GraphicsPath Rounded(Rectangle r, int radius)
    {
        var path = new GraphicsPath();
        if (r.Width <= 0 || r.Height <= 0) return path;
        radius = Math.Clamp(radius, 0, Math.Min(r.Width, r.Height) / 2);
        if (radius == 0) { path.AddRectangle(r); return path; }
        var d = radius * 2;
        path.AddArc(r.X, r.Y, d, d, 180, 90);
        path.AddArc(r.Right - d, r.Y, d, d, 270, 90);
        path.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
        path.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
        path.CloseFigure();
        return path;
    }

    /// <summary>Surface moved a little towards the text colour: hover state of rows and buttons.</summary>
    public static Color SurfaceHover => OpsisTheme.Current.SurfaceHover;

    /// <summary>The Glass state when the current theme is a Glass theme that is switched on, else null.</summary>
    public static GlassState? Glass => OpsisTheme.Current is IGlassTheme { Glass.Active: true } g ? g.Glass : null;

    /// <summary>A control's corner radius: the Glass radius (scaled) when Glass is on, else the control's own default.</summary>
    public static int Radius(int defaultRadius, float scale = 1f) => Glass is { } g ? (int)Math.Round(g.CornerRadius * scale) : defaultRadius;

    /// <summary>The 1 px light edge of Glass (brighter at the top, fading down). Does nothing when Glass is off or the tier is Low.</summary>
    public static void GlassRim(Graphics g, GraphicsPath outline, Rectangle bounds)
    {
        if (OpsisTokens.HighContrast || Glass is not { Rim: > 0 } glass || bounds.Width < 2 || bounds.Height < 2) return;
        var dark = OpsisTheme.Current.IsDark;
        var baseColor = dark ? Color.White : Color.Black;
        var gloss = 0.5 + glass.Gloss; // 0.5 .. 1.5: a glossier theme has a brighter edge
        var top = Color.FromArgb(Math.Clamp((int)(110 * glass.Rim * gloss), 0, 255), baseColor);
        var bottom = Color.FromArgb(Math.Clamp((int)(18 * glass.Rim * gloss), 0, 255), baseColor);
        using var brush = new LinearGradientBrush(bounds, top, bottom, LinearGradientMode.Vertical);
        using var pen = new Pen(brush, 1f);
        g.DrawPath(pen, outline);
    }

    /// <summary>Shared glossy fill for existing controls; no separate GlassButton class.</summary>
    public static void FillSurface(Graphics g, GraphicsPath path, Rectangle bounds, Color fill)
    {
        if (Glass is { Gloss: > 0 } glass && !OpsisTokens.HighContrast && bounds.Width > 1 && bounds.Height > 1)
        {
            var top = Blend(fill, OpsisTheme.Current.IsDark ? Color.White : Color.Black, .10 * glass.Gloss);
            using var gradient = new LinearGradientBrush(bounds, top, fill, LinearGradientMode.Vertical);
            g.FillPath(gradient, path);
        }
        else { using var brush = new SolidBrush(fill); g.FillPath(brush, path); }
    }

    public static Color Blend(Color a, Color b, double t) => Color.FromArgb(
        (int)(a.R + (b.R - a.R) * t), (int)(a.G + (b.G - a.G) * t), (int)(a.B + (b.B - a.B) * t));

    /// <summary>The colour behind a control: the BackColor of the nearest ancestor that has an opaque one, else the theme background.</summary>
    public static Color Backdrop(Control c)
    {
        for (var p = c.Parent; p is not null; p = p.Parent)
            if (p.BackColor.A == 255) return p.BackColor;
        return OpsisTheme.Current.Background;
    }

    /// <summary>
    /// Starts a control's paint with what is behind it. Under a transparent parent it lets the parent paint (gradient, glass, an ancestor's colour);
    /// otherwise it clears with <see cref="Backdrop"/>. Never an antialiased fill (that leaves a faint edge line).
    /// </summary>
    internal static void ClearBackdrop(Graphics g, Control c)
    {
        g.Clear(Backdrop(c));
        if (c.Parent is not { BackColor.A: < 255 }) return;
        // Not ButtonRenderer.DrawParentBackground: it needs visual styles, which some high-contrast setups turn off,
        // while the system call behind it only asks the parent to paint and works either way.
        var area = new NativeRect { Right = c.Width, Bottom = c.Height };
        var hdc = g.GetHdc();
        try { DrawThemeParentBackground(c.Handle, hdc, ref area); }
        finally { g.ReleaseHdc(hdc); }
    }

    [System.Runtime.InteropServices.StructLayout(System.Runtime.InteropServices.LayoutKind.Sequential)]
    private struct NativeRect { public int Left, Top, Right, Bottom; }

    [System.Runtime.InteropServices.DllImport("uxtheme.dll")]
    private static extern int DrawThemeParentBackground(IntPtr hwnd, IntPtr hdc, ref NativeRect rect);
}

/// <summary>Gives the controls of the library one place to ask for the DPI factor, so tests can pretend 150 % / 200 %.</summary>
public interface IScaledControl
{
    /// <summary>1.0 at 96 DPI, 1.5 at 144 DPI.</summary>
    float ScaleFactor { get; }
}
