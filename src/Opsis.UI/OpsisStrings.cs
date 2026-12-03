using System.Globalization;
using System.Reflection;
using System.Text.Json;

namespace Opsis.UI;

/// <summary>
/// The words every Opsis app needs (OK, Cancel, Reset, "Restart needed", update texts, family window, ...) translated ONCE for the whole family, embedded as
/// <c>Locales/common.&lt;code&gt;.json</c> (keys <c>ui.*</c>, 14 languages). An app asks <see cref="T(string)"/>; the order is
/// application override (its own translation of that key, if it has one) -> common[language] -> common[English] -> the key itself.
/// Keys are ADD-ONLY (never renamed or removed), so an older app built against a newer library keeps working.
/// </summary>
public static class OpsisStrings
{
    /// <summary>The languages with a common file.</summary>
    public static readonly IReadOnlyList<string> SupportedLanguages = new[] { "en", "el", "de", "fr", "es", "it", "pt", "ru", "tr", "ar", "hi", "ja", "ko", "zh" };

    private static readonly object Gate = new();
    private static readonly Dictionary<string, Dictionary<string, string>> Loaded = new();
    private static string language = Normalize(CultureInfo.CurrentUICulture.Name);

    /// <summary>The app's own translation of a key (return null when it has none). Checked first.</summary>
    public static Func<string, string?>? AppOverride { get; set; }

    /// <summary>Raised when <see cref="Language"/> changes, so windows can redraw their texts.</summary>
    public static event Action? LanguageChanged;

    /// <summary>The current language as a two-letter code. Accepts culture names ("el-GR", "zh-Hans-CN") and falls back to English for a language without a file.</summary>
    public static string Language
    {
        get => language;
        set
        {
            var next = Normalize(value);
            if (next == language) return;
            language = next;
            LanguageChanged?.Invoke();
        }
    }

    /// <summary>Two-letter code of a culture name or code; "en" when the language has no common file.</summary>
    public static string Normalize(string? culture)
    {
        if (string.IsNullOrWhiteSpace(culture)) return "en";
        var code = culture.Trim().Replace('_', '-').Split('-')[0].ToLowerInvariant();
        return SupportedLanguages.Contains(code) ? code : "en";
    }

    /// <summary>The text of <paramref name="key"/> in the current language (see the class remarks for the fallback order).</summary>
    public static string T(string key)
    {
        if (AppOverride?.Invoke(key) is { Length: > 0 } own) return own;
        if (Table(language).TryGetValue(key, out var text) && text.Length > 0) return text;
        if (Table("en").TryGetValue(key, out var english) && english.Length > 0) return english;
        return key;
    }

    /// <summary>Like <see cref="T(string)"/> with <c>string.Format</c> placeholders; a bad format never throws (the unformatted text is returned).</summary>
    public static string T(string key, params object?[] args)
    {
        var text = T(key);
        try { return string.Format(CultureInfo.CurrentCulture, text, args); }
        catch (FormatException) { return text; }
    }

    /// <summary>True when the common files (English at least) know the key.</summary>
    public static bool Has(string key) => Table("en").ContainsKey(key);

    /// <summary>Every key of a language file (for tests and tools).</summary>
    public static IReadOnlyDictionary<string, string> Keys(string code) => Table(Normalize(code));

    private static Dictionary<string, string> Table(string code)
    {
        lock (Gate)
        {
            if (Loaded.TryGetValue(code, out var t)) return t;
            t = new Dictionary<string, string>(StringComparer.Ordinal);
            try
            {
                var asm = typeof(OpsisStrings).Assembly;
                using var s = asm.GetManifestResourceStream($"Opsis.UI.Locales.common.{code}.json");
                if (s != null) t = JsonSerializer.Deserialize<Dictionary<string, string>>(s) ?? t;
            }
            catch (Exception ex) when (ex is JsonException or InvalidOperationException) { /* a damaged file must not break the app: it falls back to English */ }
            Loaded[code] = t;
            return t;
        }
    }
}
