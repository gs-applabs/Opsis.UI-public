using System.Reflection;
using System.Text.Json;
using System.Text.RegularExpressions;
using Xunit;

namespace Opsis.UI.Tests;

// The common translations (Locales/common.<code>.json, keys ui.*): complete in every language, same placeholders, no English leftovers, no duplicate keys, add-only.
[Collection("strings")]
public sealed class StringsTests
{
    private static readonly string[] Codes = { "en", "el", "de", "fr", "es", "it", "pt", "ru", "tr", "ar", "hi", "ja", "ko", "zh" };

    private static string Raw(string code)
    {
        using var s = typeof(OpsisStrings).Assembly.GetManifestResourceStream($"Opsis.UI.Locales.common.{code}.json")!;
        using var r = new StreamReader(s);
        return r.ReadToEnd();
    }

    private static Dictionary<string, string> Parse(string code) => JsonSerializer.Deserialize<Dictionary<string, string>>(Raw(code))!;

    [Fact]
    public void EveryLanguageHasAFile() => Assert.All(Codes, c => Assert.NotNull(typeof(OpsisStrings).Assembly.GetManifestResourceStream($"Opsis.UI.Locales.common.{c}.json")));

    [Fact]
    public void AllLanguagesHaveExactlyTheSameKeys()
    {
        var en = Parse("en").Keys.ToHashSet();
        Assert.True(en.Count >= 40);
        foreach (var c in Codes)
        {
            var keys = Parse(c).Keys.ToHashSet();
            Assert.True(keys.SetEquals(en), $"{c}: missing [{string.Join(", ", en.Except(keys))}] extra [{string.Join(", ", keys.Except(en))}]");
        }
    }

    [Fact]
    public void KeysAreUniqueInsideEveryFile()
    {
        foreach (var c in Codes)
        {
            var keys = Regex.Matches(Raw(c), "^\\s*\"(ui\\.[^\"]+)\"\\s*:", RegexOptions.Multiline).Select(m => m.Groups[1].Value).ToList();
            Assert.Equal(keys.Count, keys.Distinct().Count());
        }
    }

    [Fact]
    public void PlaceholdersMatchEnglishAndNoValueIsEmpty()
    {
        var en = Parse("en");
        foreach (var c in Codes)
            foreach (var (k, v) in Parse(c))
            {
                Assert.False(string.IsNullOrWhiteSpace(v), $"{c}/{k} is empty");
                var a = Regex.Matches(en[k], "\\{\\d+\\}").Select(m => m.Value).OrderBy(x => x);
                var b = Regex.Matches(v, "\\{\\d+\\}").Select(m => m.Value).OrderBy(x => x);
                Assert.True(a.SequenceEqual(b), $"{c}/{k}: placeholders differ");
            }
    }

    [Fact]
    public void NoEnglishLeftoverInOtherLanguages()
    {
        var en = Parse("en");
        // words that are legitimately the same in several languages ("OK", "Plugins" ...)
        var same = new HashSet<string> { "ui.ok", "ui.about.plugins", "ui.auto", "ui.on", "ui.no" };
        var problems = new List<string>();
        foreach (var c in Codes.Where(c => c != "en"))
            foreach (var (k, v) in Parse(c))
                if (v == en[k] && !same.Contains(k)) problems.Add($"{c}/{k} = '{v}'");
        Assert.True(problems.Count == 0, string.Join("\n", problems));
    }

    [Theory]
    [InlineData("el-GR", "el")]
    [InlineData("zh-Hans-CN", "zh")]
    [InlineData("de_DE", "de")]
    [InlineData("AR", "ar")]
    [InlineData("sv-SE", "en")]          // no file: English
    [InlineData("", "en")]
    [InlineData(null, "en")]
    public void LanguageCodesAreNormalised(string? input, string expected) => Assert.Equal(expected, OpsisStrings.Normalize(input));

    [Fact]
    public void FallbackOrderIsOverrideThenLanguageThenEnglishThenKey()
    {
        var before = (OpsisStrings.Language, OpsisStrings.AppOverride);
        try
        {
            OpsisStrings.AppOverride = null;
            OpsisStrings.Language = "el";
            Assert.Equal("Ακύρωση", OpsisStrings.T("ui.cancel"));
            OpsisStrings.AppOverride = k => k == "ui.cancel" ? "Άκυρο!" : null;
            Assert.Equal("Άκυρο!", OpsisStrings.T("ui.cancel"));                  // the app's own word wins
            Assert.Equal("Κλείσιμο", OpsisStrings.T("ui.close"));                // other keys still come from the common file
            OpsisStrings.AppOverride = null;
            OpsisStrings.Language = "sv";                                          // a language without a file -> English
            Assert.Equal("Cancel", OpsisStrings.T("ui.cancel"));
            Assert.Equal("ui.does.not.exist", OpsisStrings.T("ui.does.not.exist")); // unknown key -> the key
            Assert.False(OpsisStrings.Has("ui.does.not.exist"));
            Assert.True(OpsisStrings.Has("ui.reset"));
        }
        finally { OpsisStrings.AppOverride = before.AppOverride; OpsisStrings.Language = before.Language; }
    }

    [Fact]
    public void FormattingFillsPlaceholdersAndNeverThrows()
    {
        var before = OpsisStrings.Language;
        try
        {
            OpsisStrings.Language = "en";
            Assert.Equal("Saved: Grid size", OpsisStrings.T("ui.saved", "Grid size"));
            Assert.Equal("Failed: Grid size (disk full)", OpsisStrings.T("ui.failed", "Grid size", "disk full"));
            Assert.Equal("OK", OpsisStrings.T("ui.ok", 1, 2));                      // extra arguments are ignored
            Assert.NotNull(OpsisStrings.T("ui.failed", "only one argument"));       // too few arguments: no exception
        }
        finally { OpsisStrings.Language = before; }
    }

    [Fact]
    public void ChangingTheLanguageRaisesTheEventOnlyWhenItChanges()
    {
        var before = OpsisStrings.Language;
        int raised = 0; void On() => raised++;
        OpsisStrings.LanguageChanged += On;
        try
        {
            OpsisStrings.Language = "de"; OpsisStrings.Language = "de-DE"; OpsisStrings.Language = "fr";
            Assert.Equal(before == "de" ? 1 : 2, raised);
        }
        finally { OpsisStrings.LanguageChanged -= On; OpsisStrings.Language = before; }
    }

    [Fact]
    public void KeysAreAddOnly_TheFirstReleaseKeysAreStillThere()
    {
        // the keys of Opsis.UI 0.3.0: never remove or rename one (a newer DLL must keep serving older apps)
        string[] frozen = { "ui.ok", "ui.cancel", "ui.close", "ui.apply", "ui.reset", "ui.restartNeeded", "ui.saved", "ui.failed", "ui.auto", "ui.low", "ui.balanced", "ui.high",
            "ui.update.install", "ui.update.confirm", "ui.update.verifyFailed", "ui.familyTitle", "ui.welcomeTitle", "ui.about", "ui.help", "ui.history", "ui.license", "ui.security", "ui.networkError" };
        var en = Parse("en");
        Assert.All(frozen, k => Assert.True(en.ContainsKey(k), k + " was removed"));
    }
}

public sealed class HygieneTests
{
    [Fact]
    public void TheLibraryDllCarriesNoPersonalDataOrBuildPaths()
    {
        var b = (char)92;
        var bytes = File.ReadAllBytes(typeof(OpsisStrings).Assembly.Location);
        var ascii = System.Text.Encoding.Latin1.GetString(bytes);
        var utf16 = System.Text.Encoding.Unicode.GetString(bytes);
        foreach (var p in new[] { "C:" + b + "Users" + b, "C:" + b + "w" + b, "@gmail.", "/Users/", "D:" + b + "a" + b })
            Assert.False(ascii.Contains(p, StringComparison.OrdinalIgnoreCase) || utf16.Contains(p, StringComparison.OrdinalIgnoreCase), "the DLL contains '" + p + "'");
    }

    [Fact]
    public void TheLicenceIsTheStandardMitText()
    {
        var d = new DirectoryInfo(AppContext.BaseDirectory);
        while (d != null && !File.Exists(Path.Combine(d.FullName, "LICENSE"))) d = d.Parent;
        var text = File.ReadAllText(Path.Combine(d!.FullName, "LICENSE")).Replace("\r\n", "\n");
        Assert.StartsWith("MIT License\n\nCopyright (c) 2026 gs-applabs\n\nPermission is hereby granted", text);
    }
}
