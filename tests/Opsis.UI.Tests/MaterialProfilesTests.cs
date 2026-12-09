using Xunit;

namespace Opsis.UI.Tests;

[Collection("ui")]
public sealed class MaterialProfilesTests
{
    [Fact]
    public void EveryNamedProfileRoundTripsAndPreservesAccessibility()
    {
        foreach (var name in GlassMaterialProfiles.Names)
        {
            var source = GlassMaterialProfiles.Create(name);
            var result = GlassMaterialProfiles.Import(GlassMaterialProfiles.Export(source));
            Assert.Equal(source.Mode, result.Mode);
            Assert.Equal(source.Glossy, result.Glossy);
            Assert.Equal(source.Dispersion, result.Dispersion);
            Assert.Equal(source.Microtexture, result.Microtexture);
            var target = new GlassSettings { ReducedEffects = true, FontSize = 16 };
            GlassMaterialProfiles.ApplyTo(target, result);
            Assert.True(target.ReducedEffects);
            Assert.Equal(16f, target.FontSize);
        }
    }

    [Fact]
    public void ProfileImportRejectsOversizeOrUnknownSchemaAndClampsValues()
    {
        Assert.Throws<InvalidDataException>(() => GlassMaterialProfiles.Import(new string('x',16385)));
        Assert.Throws<InvalidDataException>(() => GlassMaterialProfiles.Import("{\"Schema\":2,\"Material\":{}}"));
        var s = GlassMaterialProfiles.Import("{\"Schema\":1,\"Material\":{\"Intensity\":999,\"Blur\":-30,\"Dispersion\":900,\"Tier\":\"999\",\"TintColor\":\"bad\"}}");
        Assert.Equal(100,s.Intensity);
        Assert.Equal(0,s.Blur);
        Assert.Equal(100,s.Dispersion);
        Assert.Equal("Auto",s.Tier);
        Assert.StartsWith("#",s.TintColor);
    }

    [Fact]
    public void AdaptiveAccentNeverOverridesExplicitUserAccent()
    {
        Sta.Run(() =>
        {
            var old = GlassManager.WallpaperAccent;
            try
            {
                GlassManager.SetWallpaperAccent(Color.Gold);
                var s = GlassSettings.CreateSignature();
                s.AdaptiveAccent = true;
                var state = GlassState.Resolve(s);
                Assert.Equal(Color.Gold,new GlassTheme(OpsisThemes.SignatureGlass,s,state).Accent);
                s.AccentColor = "#FF0000";
                Assert.Equal(Color.Red.ToArgb(),new GlassTheme(OpsisThemes.SignatureGlass,s,state).Accent.ToArgb());
            }
            finally { GlassManager.SetWallpaperAccent(old); }
        });
    }
}
