using Xunit;

namespace Opsis.UI.Tests;

[Collection("strings")]
public sealed class Shared043Tests
{
    private static FlatToggle Toggle(string text, string desc = "") => new() { Text = text, Description = desc, Checked = true };

    [Theory]
    [InlineData(420)] [InlineData(700)] [InlineData(1200)]
    public void AppRowsFollowTheCardWidthAndStayInside(int width) => Sta.Run(() =>
    {
        using var page = new SettingsPage { Size = new Size(width, 500) };
        page.CreateControl();
        var card = new SettingsCard { Title = "Startup", ShowReset = true };
        card.AddControl(Toggle("Start with Windows", "Starts hidden in the tray"));
        card.AddControl(Toggle("Restore the last session"));
        var flow = new FlowLayoutPanel { AutoSize = true, WrapContents = false };
        flow.Controls.Add(new Label { Text = "Language:", AutoSize = true });
        flow.Controls.Add(new FlatComboBox { Width = 240, Height = 32 });
        card.AddControl(flow);
        var adv = new AdvancedSection();
        adv.AddControl(Toggle("Fast startup"));
        card.Add(adv);
        page.AddCard(card);
        page.DoLayoutPage();
        Assert.Equal(0, page.AutoScrollMinSize.Width);
        foreach (var c in card.Items.Where(i => i is FlatToggle))
            Assert.True(c.Right <= card.Width, $"toggle {c.Right} in card {card.Width}");
        Assert.True(flow.Right <= card.Width + 1, "flow row limited to the card");
        Assert.False(adv.Extras[0].Visible);          // collapsed
        adv.Expanded = true; card.LayoutFor(card.Width);
        Assert.True(adv.Extras[0].Visible);
    });

    [Fact]
    public void SettingsRowSuppliesAccessibleLabelsAndUpdatesInheritedValues() => Sta.Run(() =>
    {
        using var row = new SettingsRow { Title = "Position", Description = "Choose a desktop anchor" };
        var editor = new NumericUpDown();
        row.Editor = editor;
        Assert.Equal("Position", editor.AccessibleName);
        Assert.Equal("Choose a desktop anchor", editor.AccessibleDescription);
        row.Title = "Θέση";
        row.Description = "Επιλογή θέσης";
        Assert.Equal("Θέση", editor.AccessibleName);
        Assert.Equal("Επιλογή θέσης", editor.AccessibleDescription);
        editor.AccessibleName = "Custom position";
        editor.AccessibleDescription = "Custom context";
        row.Title = "New title";
        row.Description = "New description";
        Assert.Equal("Custom position", editor.AccessibleName);
        Assert.Equal("Custom context", editor.AccessibleDescription);
    });

    [Fact]
    public void SettingsRowRespectsExplicitEditorAccessibility() => Sta.Run(() =>
    {
        using var row = new SettingsRow { Title = "Settings", Description = "General description" };
        var editor = new Button { AccessibleName = "Provider action", AccessibleDescription = "Provider-specific help" };
        row.Editor = editor;
        Assert.Equal("Provider action", editor.AccessibleName);
        Assert.Equal("Provider-specific help", editor.AccessibleDescription);
    });

    [Fact]
    public void AdvancedSectionPreservesCallerTitleAndTranslatesDefault() => Sta.Run(() =>
    {
        var original = OpsisStrings.Language;
        try
        {
            OpsisStrings.Language = "en";
            using var standard = new AdvancedSection();
            using var custom = new AdvancedSection { Title = "Audio devices" };
            OpsisStrings.Language = "el";
            Assert.Equal(OpsisStrings.T("ui.advanced"), standard.Title);
            Assert.Equal("Audio devices", custom.Title);
            custom.Title = "";
            Assert.Equal(OpsisStrings.T("ui.advanced"), custom.Title);
            OpsisStrings.Language = "en";
            Assert.Equal(OpsisStrings.T("ui.advanced"), custom.Title);
        }
        finally { OpsisStrings.Language = original; }
    });

    [Fact]
    public void SearchFindsAppRowsInsideAdvancedAndOpensTheGroup() => Sta.Run(() =>
    {
        using var page = new SettingsPage { Size = new Size(800, 500) };
        page.CreateControl();
        var card = new SettingsCard { Title = "Windows" };
        card.AddControl(Toggle("Transparency effects", "Uses the Windows setting"));
        var adv = new AdvancedSection();
        adv.AddControl(Toggle("Fast startup (Windows)", "needs administrator rights"));
        card.Add(adv);
        page.AddCard(card);
        Assert.Equal(1, page.ApplyFilter("administrator"));
        Assert.True(adv.Expanded);
        Assert.Equal(1, page.ApplyFilter("transparency"));
        Assert.Equal(0, page.ApplyFilter("zzz"));
        Assert.Equal(2, page.ApplyFilter(""));
    });
    [Fact]
    public void AdvancedSearchPreservesConsumerTagsAndDoesNotInterpretThemAsFilterState() => Sta.Run(() =>
    {
        using var card = new SettingsCard { Width = 800 };
        var section = new AdvancedSection();
        var consumerTag = new object();
        var row = new SettingsRow { Title = "Audio", Tag = consumerTag };
        var extra = Toggle("Display");
        extra.Tag = "filtered-out"; // valid consumer data, not a search flag
        section.Add(row);
        section.AddControl(extra);
        card.Add(section);
        Assert.Equal(1, card.ApplyFilter("Audio"));
        card.LayoutFor(800);
        Assert.True(row.Visible);
        Assert.False(extra.Visible);
        Assert.Same(consumerTag, row.Tag);
        Assert.Equal("filtered-out", extra.Tag);
        Assert.Equal(1, card.ApplyFilter("Display"));
        card.LayoutFor(800);
        Assert.False(row.Visible);
        Assert.True(extra.Visible);
        Assert.Equal(2, card.ApplyFilter(""));
        card.LayoutFor(800);
        Assert.True(row.Visible);
        Assert.True(extra.Visible);
        Assert.Same(consumerTag, row.Tag);
        Assert.Equal("filtered-out", extra.Tag);
    });

}

[Collection("strings")]
public sealed class GlossTests
{
    [Fact]
    public void PresetsSetGlossRimAndShadowAndAreOrdered()
    {
        var s = new GlassSettings();
        s.ApplyGlossPreset(GlossPreset.Subtle);
        var subtle = (s.Glossy, s.RimLight, s.Shadow);
        s.ApplyGlossPreset(GlossPreset.VeryGlassy);
        var very = (s.Glossy, s.RimLight, s.Shadow);
        Assert.True(very.Glossy > subtle.Glossy && very.RimLight > subtle.RimLight && very.Shadow > subtle.Shadow);
        Assert.Equal(GlossPreset.VeryGlassy, GlossPresets.Nearest(100));
        Assert.Equal(GlossPreset.Subtle, GlossPresets.Nearest(0));
        Assert.Equal(GlossPreset.Glass, GlossPresets.Nearest(55));
    }

    [Fact]
    public void GlossReachesTheStateAndIsZeroOnTheLowTier()
    {
        GlassEnvironment.TransparencyEnabledOverride = () => true; GlassEnvironment.HighContrastOverride = () => false; GlassEnvironment.Windows11Override = () => true;
        try
        {
            GlassEnvironment.MachineTierOverride = () => GlassTier.High;
            Assert.Equal(0.9, GlassState.Resolve(new GlassSettings { Mode = "Glass", Glossy = 90 }).Gloss, 3);
            GlassEnvironment.MachineTierOverride = () => GlassTier.Low;
            Assert.Equal(0.0, GlassState.Resolve(new GlassSettings { Mode = "Glass", Glossy = 90 }).Gloss, 3);
        }
        finally { GlassEnvironment.TransparencyEnabledOverride = null; GlassEnvironment.HighContrastOverride = null; GlassEnvironment.Windows11Override = null; GlassEnvironment.MachineTierOverride = null; }
    }

    [Fact]
    public void ResetEffectsAlsoResetsGloss()
    {
        var s = new GlassSettings { Glossy = 5 };
        s.ResetEffects();
        Assert.Equal(55, s.Glossy);
    }
}
