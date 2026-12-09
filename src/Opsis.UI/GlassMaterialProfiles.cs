using System.Text.Json;

namespace Opsis.UI;

/// <summary>Portable data-only material presets. Never imports paths, scripts or executable content.</summary>
public static class GlassMaterialProfiles
{
    public static readonly IReadOnlyList<string> Names = Array.AsReadOnly(new[] { "Signature", "Liquid", "Frosted", "Native", "Solid" });

    public static GlassSettings Create(string name)
    {
        var s = GlassSettings.CreateSignature();
        switch (name)
        {
            case "Signature": break;
            case "Liquid": s.Blur = 8; s.Glossy = 95; s.Dispersion = 65; s.Microtexture = 0; s.InteractiveLight = 70; break;
            case "Frosted": s.Blur = 40; s.Glossy = 25; s.Dispersion = 0; s.Microtexture = 35; s.InteractiveLight = 0; break;
            case "Native": s.Tier = "Medium"; s.Blur = 0; s.Glossy = 0; s.Dispersion = 0; s.Microtexture = 0; s.InteractiveLight = 0; break;
            case "Solid": s.Mode = "Solid"; break;
            default: throw new ArgumentException("Unknown material profile", nameof(name));
        }
        return s;
    }

    private sealed record Envelope(int Schema, GlassSettings Material);
    private static readonly JsonSerializerOptions Json = new() { WriteIndented = true, MaxDepth = 8 };
    public static string Export(GlassSettings source) => JsonSerializer.Serialize(new Envelope(1, Normalize(source)), Json);

    public static GlassSettings Import(string text)
    {
        ArgumentNullException.ThrowIfNull(text);
        if (System.Text.Encoding.UTF8.GetByteCount(text) > 16384) throw new InvalidDataException("Material profile exceeds 16 KiB.");
        var profile = JsonSerializer.Deserialize<Envelope>(text, Json);
        if (profile is not { Schema: 1, Material: not null }) throw new InvalidDataException("Unsupported material profile.");
        return Normalize(profile.Material);
    }

    public static GlassSettings Normalize(GlassSettings source)
    {
        ArgumentNullException.ThrowIfNull(source);
        var s = source.Clone();
        s.Mode = s.ModeValue.ToString();
        s.BaseTheme = OpsisThemes.TryGet(s.BaseTheme ?? "") == null ? "dark" : s.BaseTheme;
        s.TintColor = GlassSettings.ToHex(GlassSettings.ParseColor(s.TintColor, Color.FromArgb(21,52,81)));
        s.AccentColor = s.AccentColor == null ? null : GlassSettings.ToHex(GlassSettings.ParseColor(s.AccentColor, Color.FromArgb(126,219,255)));
        s.Tier = new[] {"Auto","Low","Medium","High"}.FirstOrDefault(x => x.Equals(s.Tier,StringComparison.OrdinalIgnoreCase)) ?? "Auto";
        s.Intensity = Math.Clamp(s.Intensity,0,100); s.Blur = Math.Clamp(s.Blur,0,40);
        s.CornerRadius = Math.Clamp(s.CornerRadius,0,24); s.RimLight = Math.Clamp(s.RimLight,0,100);
        s.Shadow = Math.Clamp(s.Shadow,0,100); s.Glossy = Math.Clamp(s.Glossy,0,100);
        s.Dispersion = Math.Clamp(s.Dispersion,0,100); s.Microtexture = Math.Clamp(s.Microtexture,0,100);
        s.InteractiveLight = Math.Clamp(s.InteractiveLight,0,100);
        s.FontFamily = string.IsNullOrWhiteSpace(s.FontFamily) || s.FontFamily.Length > 64 ? "Segoe UI" : s.FontFamily;
        s.FontSize = float.IsFinite(s.FontSize) ? Math.Clamp(s.FontSize,8,32) : 9.5f;
        return s;
    }

    // Copy properties into the host-owned object rather than replace its reference.
    public static void ApplyTo(GlassSettings target, GlassSettings source)
    {
        ArgumentNullException.ThrowIfNull(target);
        var s = Normalize(source);
        target.Mode = s.Mode; target.BaseTheme = s.BaseTheme; target.TintColor = s.TintColor;
        target.AccentColor = s.AccentColor; target.Intensity = s.Intensity; target.Blur = s.Blur;
        target.CornerRadius = s.CornerRadius; target.RimLight = s.RimLight; target.Shadow = s.Shadow;
        target.Glossy = s.Glossy; target.Tier = s.Tier; target.Dispersion = s.Dispersion;
        target.Microtexture = s.Microtexture; target.InteractiveLight = s.InteractiveLight;
        target.AdaptiveAccent = s.AdaptiveAccent;
        // Host accessibility and typography choices are never overridden by a material.
    }
}
