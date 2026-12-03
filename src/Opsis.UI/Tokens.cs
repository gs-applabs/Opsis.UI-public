namespace Opsis.UI;

/// <summary>
/// 0.5.0: the ONE token set of the family look (taken from the GearWin WPF styles): radius, spacing, type sizes, shadow, animation durations and the
/// status colours that are not part of <see cref="IOpsisTheme"/>. Every 0.5.0 control reads its numbers here, never a literal of its own.
/// All pixel values are 96-DPI values: pass them through <see cref="Px(int, float)"/> (or <see cref="Px(int, Control)"/>) to get device pixels.
/// Colours: <see cref="Danger"/>, <see cref="Warning"/>, <see cref="Success"/>, <see cref="Info"/> have a dark, a light and a high-contrast variant.
/// The same numbers are exported in <c>docs/tokens.json</c> (Δ1) for the WPF / Electron stacks.
/// </summary>
public static class OpsisTokens
{
    // radius (GearWin AppCornerRadius = 8, pills 14, scroll thumb 4, accent bar 2)
    public const int RadiusSmall = 4;
    public const int RadiusControl = 8;
    public const int RadiusCard = 8;
    public const int RadiusPill = 14;
    public const int RadiusBar = 2;

    // spacing scale (GearWin: card padding 16, gap 8/16, button padding 14,8, pill padding 18,9)
    public const int SpaceXs = 4;
    public const int SpaceS = 8;
    public const int SpaceM = 12;
    public const int SpaceL = 16;
    public const int SpaceXl = 24;
    public const int CardPadding = 16;
    public const int ControlHeight = 32;
    public const int RowHeight = 32;
    public const int ScrollBarThickness = 12;

    // type (pt)
    public const float FontCard = 14f;
    public const float FontBody = 13f;
    public const float FontSub = 12f;

    // card hover lift: GearWin CardStyle = translate -2 px, DropShadow blur 8, depth 3, opacity 0 -> 0.32 in 150 ms
    public const int LiftPx = 2;
    public const int ShadowBlurPx = 8;
    public const int ShadowDepthPx = 3;
    public const float ShadowOpacity = 0.32f;
    /// <summary>Room a card keeps around its body for the shadow (WinForms cannot paint outside its own bounds).</summary>
    public const int ShadowInsetPx = 10;

    // animation durations (ms)
    public const int DurationHover = 150;     // card lift, row/pill hover
    public const int DurationFast = 120;      // button colour, toggle, focus
    public const int DurationPulse = 800;     // attention dot (GearWin PulsingIconContainerStyle)
    public const int DurationMarquee = 1400;  // indeterminate progress

    /// <summary>Tests can force High Contrast on/off; null = ask Windows.</summary>
    public static bool? HighContrastOverride { get; set; }

    public static bool HighContrast => HighContrastOverride ?? SystemInformation.HighContrast;

    public static int Px(int value, float scale) => (int)Math.Round(value * scale);

    public static int Px(int value, Control c) => Px(value, c.DeviceDpi / 96f);

    public static Color Danger(IOpsisTheme t) => HighContrast ? Color.FromArgb(255, 107, 107) : t.IsDark ? Color.FromArgb(239, 83, 80) : Color.FromArgb(211, 47, 47);

    public static Color Warning(IOpsisTheme t) => HighContrast ? Color.FromArgb(255, 221, 0) : t.IsDark ? Color.FromArgb(255, 167, 38) : Color.FromArgb(190, 100, 0);

    public static Color Success(IOpsisTheme t) => HighContrast ? Color.FromArgb(102, 255, 140) : t.IsDark ? Color.FromArgb(102, 187, 106) : Color.FromArgb(46, 125, 50);

    public static Color Info(IOpsisTheme t) => t.Accent;

    /// <summary>Colour of a scroll thumb: the border colour, stronger when hot (HC: the text colour).</summary>
    public static Color ScrollThumb(IOpsisTheme t, bool hot) => HighContrast ? t.Text : hot ? FlatDraw.Blend(t.Border, t.Text, 0.35) : t.Border;

    /// <summary>The ordinary text colour on a status fill (white on the dark variants, black on bright fills).</summary>
    public static Color OnStatus(Color fill) => fill.GetBrightness() > 0.6f ? Color.Black : Color.White;
}
