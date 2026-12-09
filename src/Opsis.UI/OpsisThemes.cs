namespace Opsis.UI;

/// <summary>
/// The shared theme file of the Opsis family: the same named palettes in every app (Opsis, Opsis News Crawler, Opsis Appearance), so a theme
/// looks identical everywhere. Values are the ones of Opsis' own UiPalette (Background, Surface, Border, Text, TextMuted, Accent).
/// An app picks a palette by name and hands it to <see cref="OpsisTheme.Use"/> (directly, or through its own adapter).
/// </summary>
public static class OpsisThemes
{
    public static OpsisPalette Midnight { get; } = new(true, Color.FromArgb(11, 16, 32), Color.FromArgb(22, 31, 58), Color.FromArgb(45, 58, 96),
        Color.FromArgb(232, 238, 255), Color.FromArgb(120, 134, 170), Color.FromArgb(110, 168, 255));

    public static OpsisPalette Forest { get; } = new(true, Color.FromArgb(13, 20, 16), Color.FromArgb(24, 38, 30), Color.FromArgb(48, 72, 58),
        Color.FromArgb(232, 245, 236), Color.FromArgb(122, 148, 132), Color.FromArgb(72, 214, 140));

    public static OpsisPalette Dawn { get; } = new(false, Color.FromArgb(251, 246, 240), Color.FromArgb(245, 236, 226), Color.FromArgb(224, 208, 190),
        Color.FromArgb(44, 32, 24), Color.FromArgb(146, 124, 106), Color.FromArgb(214, 96, 40));

    public static OpsisPalette Contrast { get; } = new(true, Color.Black, Color.FromArgb(14, 14, 14), Color.White,
        Color.White, Color.FromArgb(200, 200, 200), Color.FromArgb(255, 221, 0));

    public static OpsisPalette SignatureGlass { get; } = new(true, Color.FromArgb(7, 20, 36), Color.FromArgb(17, 43, 67), Color.FromArgb(71, 130, 169),
        Color.FromArgb(245, 250, 255), Color.FromArgb(158, 191, 214), Color.FromArgb(126, 219, 255));

    /// <summary>The names of the full palettes with their own accent (besides plain dark and light).</summary>
    public static IReadOnlyList<string> Named { get; } = new[] { "Midnight", "Forest", "Dawn", "Contrast", "SignatureGlass" };

    /// <summary>The palette of a name (case-insensitive: "midnight", "Dark", "light"), or null.</summary>
    public static OpsisPalette? TryGet(string? name) => name?.ToLowerInvariant() switch
    {
        "signatureglass" => SignatureGlass,
        "midnight" => Midnight,
        "forest" => Forest,
        "dawn" => Dawn,
        "contrast" => Contrast,
        "dark" => OpsisPalette.Dark,
        "light" => OpsisPalette.Light,
        _ => null
    };
}
