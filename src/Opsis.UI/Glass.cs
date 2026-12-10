using Microsoft.Win32;

namespace Opsis.UI;

public enum GlassMode { Solid, Glass }

/// <summary>High = Acrylic backdrop + blurred panels; Medium = Mica backdrop + low-resolution blur; Low = flat tinted panels, no blur, no system backdrop.</summary>
public enum GlassTier { Low = 0, Medium = 1, High = 2 }

/// <summary>Why Glass is not drawn although the user asked for it (shown next to the Glass option).</summary>
public enum GlassOffReason { None, UserSolid, TransparencyEffectsOff, HighContrast, ReducedEffects, SessionUnavailable }

/// <summary>Optional host-provided runtime ceilings. No hardware polling or desktop capture is performed by the library.</summary>
public sealed record GlassRuntimeLimits(bool SafeMode = false, bool Locked = false, bool Remote = false,
    bool Fullscreen = false, bool BatterySaver = false, bool GpuUnavailable = false)
{
    public bool Suspend => SafeMode || Locked || Remote;
    public GlassTier MaximumTier => Suspend || Fullscreen || BatterySaver ? GlassTier.Low : GpuUnavailable ? GlassTier.Medium : GlassTier.High;
}

/// <summary>
/// The user's Glass choices. Plain data (JSON friendly, no UI types): it is stored with <see cref="SettingsStore{T}"/> by the host and shared by every app.
/// Colours are "#RRGGBB" strings so WPF apps read the same file.
/// </summary>
public sealed class GlassSettings
{
    /// <summary>"Solid" (default) or "Glass".</summary>
    public string Mode { get; set; } = "Solid";
    /// <summary>"dark", "light" or a name of <see cref="OpsisThemes.Named"/>.</summary>
    public string BaseTheme { get; set; } = "dark";
    public string TintColor { get; set; } = "#00BCD4";
    /// <summary>Null = the accent of the base theme.</summary>
    public string? AccentColor { get; set; }
    /// <summary>0-100: how strongly the tint colours the surfaces.</summary>
    public int Intensity { get; set; } = 40;
    public int Blur { get; set; } = 24;
    public int CornerRadius { get; set; } = 10;
    /// <summary>0-100: brightness of the 1 px light edge.</summary>
    public int RimLight { get; set; } = 50;
    /// <summary>0-100.</summary>
    public int Shadow { get; set; } = 35;
    /// <summary>0.5.0: "glossy" intensity 0-100 (specular highlight, brighter rim, stronger refraction). See <see cref="GlossPresets"/>.</summary>
    public int Glossy { get; set; } = 55;
    // Additive optical settings; zero preserves the old appearance.
    public int Dispersion { get; set; }
    public int Microtexture { get; set; }
    public int InteractiveLight { get; set; }
    public bool AdaptiveAccent { get; set; }
    public string FontFamily { get; set; } = "Segoe UI";
    public float FontSize { get; set; } = 9.5f;
    /// <summary>"Auto" (follows the machine / performance tier), "Low", "Medium" or "High".</summary>
    public string Tier { get; set; } = "Auto";
    /// <summary>0.4.1: the user's "reduce effects" switch (no glass, no animation); shared with the other apps through <see cref="EffectsPolicy"/>.</summary>
    public bool ReducedEffects { get; set; }

    /// <summary>Colours section back to its defaults (tint, accent, intensity).</summary>
    public void ResetColors() { var d = new GlassSettings(); TintColor = d.TintColor; AccentColor = d.AccentColor; Intensity = d.Intensity; }

    /// <summary>Effects section back to its defaults (blur, radius, rim light, shadow, tier).</summary>
    public void ResetEffects() { var d = new GlassSettings(); Blur = d.Blur; CornerRadius = d.CornerRadius; RimLight = d.RimLight; Shadow = d.Shadow; Tier = d.Tier; Glossy = d.Glossy; Dispersion = d.Dispersion; Microtexture = d.Microtexture; InteractiveLight = d.InteractiveLight; }

    /// <summary>Applies one of the glossy presets (Subtle / Glass / Very glassy): glossy intensity, rim light and shadow together.</summary>
    public void ApplyGlossPreset(GlossPreset preset)
    {
        var p = GlossPresets.Get(preset);
        Glossy = p.Glossy; RimLight = p.RimLight; Shadow = p.Shadow;
    }

    /// <summary>Opt-in Signature preset; the host owns persistence and may customize every value.</summary>
    public static GlassSettings CreateSignature() => new()
    {
        Mode = "Glass", BaseTheme = "SignatureGlass", TintColor = "#153451", AccentColor = null,
        Intensity = 30, Blur = 28, CornerRadius = 14, RimLight = 85, Shadow = 35, Glossy = 80, Tier = "Auto", Dispersion = 20, Microtexture = 12, InteractiveLight = 35
    };

    public GlassSettings Clone() => (GlassSettings)MemberwiseClone();

    public GlassMode ModeValue => string.Equals(Mode, "Glass", StringComparison.OrdinalIgnoreCase) ? GlassMode.Glass : GlassMode.Solid;

    internal static Color ParseColor(string? hex, Color fallback)
    {
        if (string.IsNullOrWhiteSpace(hex)) return fallback;
        var h = hex.Trim().TrimStart('#');
        if (h.Length == 6 && int.TryParse(h, System.Globalization.NumberStyles.HexNumber, null, out var rgb))
            return Color.FromArgb(255, (rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255);
        return fallback;
    }

    public static string ToHex(Color c) => $"#{c.R:X2}{c.G:X2}{c.B:X2}";
}

/// <summary>The machine facts that limit Glass. Each can be replaced for tests.</summary>
public static class GlassEnvironment
{
    public static Func<bool>? TransparencyEnabledOverride { get; set; }
    public static Func<bool>? HighContrastOverride { get; set; }
    public static Func<bool>? Windows11Override { get; set; }
    public static Func<GlassTier>? MachineTierOverride { get; set; }
    /// <summary>Host supplies a snapshot on the UI thread; call GlassManager.Refresh when conditions change.</summary>
    public static Func<GlassRuntimeLimits>? RuntimeLimitsProvider { get; set; }
    public static GlassRuntimeLimits RuntimeLimits
    {
        get { try { return RuntimeLimitsProvider?.Invoke() ?? new(); } catch { return new(SafeMode: true); } }
    }

    /// <summary>Windows "Transparency effects" (Settings > Personalization > Colors).</summary>
    public static bool TransparencyEnabled
    {
        get
        {
            if (TransparencyEnabledOverride is { } f) return f();
            try
            {
                using var key = Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize");
                return key?.GetValue("EnableTransparency") is not int v || v != 0;
            }
            catch (Exception ex) when (ex is System.Security.SecurityException or UnauthorizedAccessException or IOException) { return true; }
        }
    }

    public static bool HighContrast => HighContrastOverride is { } f ? f() : SystemInformation.HighContrast;

    /// <summary>The system backdrop (Mica/Acrylic through DWM) exists from Windows 11 (build 22621 for the documented attribute).</summary>
    public static bool Windows11 => Windows11Override is { } f ? f() : Environment.OSVersion.Version.Build >= 22621;

    /// <summary>The tier of the machine; the host sets it from its performance governor (default High).</summary>
    public static GlassTier MachineTier => MachineTierOverride is { } f ? f() : GlassTier.High;
}

public enum BackdropKind { None, Mica, Acrylic }

/// <summary>The result of <see cref="Resolve"/>: what is really drawn, after the user's choice, the system settings and the tier.</summary>
public sealed record GlassState(bool Active, GlassTier Tier, GlassOffReason Reason, BackdropKind Backdrop, int BlurPx, int CornerRadius, double Intensity, double Rim, double Shadow, double Gloss = 0)
{
    public static GlassState Resolve(GlassSettings s)
    {
        ArgumentNullException.ThrowIfNull(s);
        var limits = GlassEnvironment.RuntimeLimits;
        var tier = (GlassTier)Math.Min((int)ParseTier(s.Tier), (int)limits.MaximumTier);
        if (s.ModeValue == GlassMode.Solid) return Off(GlassOffReason.UserSolid, tier);
        if (GlassEnvironment.HighContrast) return Off(GlassOffReason.HighContrast, tier);
        if (s.ReducedEffects) return Off(GlassOffReason.ReducedEffects, tier);
        if (!GlassEnvironment.TransparencyEnabled) return Off(GlassOffReason.TransparencyEffectsOff, tier);
        if (limits.Suspend) return Off(GlassOffReason.SessionUnavailable, tier);
        var backdrop = !GlassEnvironment.Windows11 ? BackdropKind.None : tier switch { GlassTier.High => BackdropKind.Acrylic, GlassTier.Medium => BackdropKind.Mica, _ => BackdropKind.None };
        var blur = tier switch { GlassTier.High => Math.Clamp(s.Blur, 0, 40), GlassTier.Medium => Math.Clamp(s.Blur, 0, 40) / 2, _ => 0 };
        return new GlassState(true, tier, GlassOffReason.None, backdrop, blur, Math.Clamp(s.CornerRadius, 0, 24),
            Math.Clamp(s.Intensity, 0, 100) / 100.0, tier == GlassTier.Low ? 0 : Math.Clamp(s.RimLight, 0, 100) / 100.0, tier == GlassTier.High ? Math.Clamp(s.Shadow, 0, 100) / 100.0 : 0,
            tier == GlassTier.Low ? 0 : Math.Clamp(s.Glossy, 0, 100) / 100.0);
    }

    private static GlassState Off(GlassOffReason r, GlassTier t) => new(false, t, r, BackdropKind.None, 0, 8, 0, 0, 0);

    /// <summary>"Auto" -> the machine tier; an explicit tier is capped by the machine tier (a weak machine never gets more than it can run).</summary>
    public static GlassTier ParseTier(string? value)
    {
        var machine = GlassEnvironment.MachineTier;
        if (!Enum.IsDefined(machine)) machine = GlassTier.Low;
        if (!Enum.TryParse<GlassTier>(value, true, out var wanted) || !Enum.IsDefined(wanted) || string.Equals(value, "Auto", StringComparison.OrdinalIgnoreCase)) return machine;
        return (GlassTier)Math.Min((int)wanted, (int)machine);
    }
}

/// <summary>A theme that also carries the Glass state; the controls read it through <see cref="FlatDraw"/> for radius and rim light.</summary>
public interface IGlassTheme : IOpsisTheme
{
    GlassState Glass { get; }
}

/// <summary>
/// The Glass theme: opaque colour tokens (tint blended into the base palette, so every control stays readable and can be drawn on a
/// layered/backdrop window without transparency) plus the <see cref="GlassState"/> for rim light and radius. Text contrast is kept >= 4.5:1.
/// </summary>
public sealed class GlassTheme : IGlassTheme
{
    private readonly IOpsisTheme baseTheme;

    public GlassTheme(IOpsisTheme baseTheme, GlassSettings settings, GlassState state)
    {
        this.baseTheme = baseTheme;
        Glass = state;
        var tint = GlassSettings.ParseColor(settings.TintColor, baseTheme.Accent);
        var k = state.Intensity;
        Background = FlatDraw.Blend(baseTheme.Background, tint, 0.22 * k);
        Surface = FlatDraw.Blend(baseTheme.Surface, tint, 0.34 * k);
        Border = FlatDraw.Blend(baseTheme.Border, tint, 0.30 * k);
        Accent = GlassSettings.ParseColor(settings.AccentColor, settings.AdaptiveAccent && GlassManager.WallpaperAccent is Color sampled ? sampled : baseTheme.Accent);
        Text = EnsureContrast(baseTheme.Text, Surface, Background);
        TextMuted = EnsureContrast(baseTheme.TextMuted, Surface, Background, 4.5);
    }

    public GlassState Glass { get; }
    public bool IsDark => baseTheme.IsDark;
    public Color Background { get; }
    public Color Surface { get; }
    public Color Border { get; }
    public Color Text { get; }
    public Color TextMuted { get; }
    public Color Accent { get; }
    public Color OnAccent => Contrast.Ratio(Color.White, Accent) >= Contrast.Ratio(Color.Black, Accent) ? Color.White : Color.Black;

    private static Color EnsureContrast(Color text, Color a, Color b, double min = 7.0)
    {
        var worst = Math.Min(Contrast.Ratio(text, a), Contrast.Ratio(text, b));
        if (worst >= min) return text;
        var target = Contrast.Ratio(Color.White, a) + Contrast.Ratio(Color.White, b) >= Contrast.Ratio(Color.Black, a) + Contrast.Ratio(Color.Black, b) ? Color.White : Color.Black;
        for (var step = 1; step <= 10; step++)
        {
            var c = FlatDraw.Blend(text, target, step / 10.0);
            if (Math.Min(Contrast.Ratio(c, a), Contrast.Ratio(c, b)) >= min) return c;
        }
        return target;
    }
}

public enum GlossPreset { Subtle, Glass, VeryGlassy }

/// <summary>The three glossy presets of the Theme page. Values are add-only.</summary>
public static class GlossPresets
{
    public static (int Glossy, int RimLight, int Shadow) Get(GlossPreset p) => p switch
    {
        GlossPreset.Subtle => (25, 30, 20),
        GlossPreset.VeryGlassy => (90, 85, 55),
        _ => (55, 50, 35)
    };

    /// <summary>The preset whose glossy value is nearest to <paramref name="glossy"/> (for showing the current choice).</summary>
    public static GlossPreset Nearest(int glossy) =>
        Enum.GetValues<GlossPreset>().OrderBy(p => Math.Abs(Get(p).Glossy - glossy)).First();
}

/// <summary>WCAG relative luminance and contrast ratio.</summary>
public static class Contrast
{
    public static double Luminance(Color c)
    {
        static double Lin(byte v) { var s = v / 255.0; return s <= 0.03928 ? s / 12.92 : Math.Pow((s + 0.055) / 1.055, 2.4); }
        return 0.2126 * Lin(c.R) + 0.7152 * Lin(c.G) + 0.0722 * Lin(c.B);
    }

    public static double Ratio(Color a, Color b)
    {
        var l1 = Luminance(a); var l2 = Luminance(b);
        if (l1 < l2) (l1, l2) = (l2, l1);
        return (l1 + 0.05) / (l2 + 0.05);
    }
}
