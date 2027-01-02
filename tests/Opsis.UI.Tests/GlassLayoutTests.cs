using System.Text.Json;
using Xunit;

namespace Opsis.UI.Tests;

// Glass theme (tokens, tiers, fallbacks, backdrop, panel, settings page) and the settings layout components (spacing, rows, cards, search, scale, window memory).
[Collection("strings")]
public sealed class GlassLayoutTests
{
    private static void WithEnv(bool transparency, bool contrast, bool win11, GlassTier machine, Action body)
    {
        GlassEnvironment.TransparencyEnabledOverride = () => transparency;
        GlassEnvironment.HighContrastOverride = () => contrast;
        GlassEnvironment.Windows11Override = () => win11;
        GlassEnvironment.MachineTierOverride = () => machine;
        var theme = OpsisTheme.Current;
        try { body(); }
        finally
        {
            GlassEnvironment.TransparencyEnabledOverride = null;
            GlassEnvironment.HighContrastOverride = null;
            GlassEnvironment.Windows11Override = null;
            GlassEnvironment.MachineTierOverride = null;
            OpsisTheme.Use(theme);
        }
    }

    private static GlassSettings Glass(string tier = "Auto") => new() { Mode = "Glass", Tier = tier };

    // ---- state / tiers / fallbacks
    [Fact]
    public void SolidModeIsNeverGlass() => WithEnv(true, false, true, GlassTier.High, () =>
    {
        var s = GlassState.Resolve(new GlassSettings { Mode = "Solid" });
        Assert.False(s.Active);
        Assert.Equal(GlassOffReason.UserSolid, s.Reason);
        Assert.Equal(BackdropKind.None, s.Backdrop);
    });

    [Fact]
    public void TransparencyEffectsOffFallsBackToSolid() => WithEnv(false, false, true, GlassTier.High, () =>
    {
        var s = GlassState.Resolve(Glass());
        Assert.False(s.Active);
        Assert.Equal(GlassOffReason.TransparencyEffectsOff, s.Reason);
    });

    [Fact]
    public void HighContrastFallsBackToSolidEvenWithTransparencyOn() => WithEnv(true, true, true, GlassTier.High, () =>
    {
        var s = GlassState.Resolve(Glass());
        Assert.False(s.Active);
        Assert.Equal(GlassOffReason.HighContrast, s.Reason);
    });

    [Theory]
    [InlineData(GlassTier.High, BackdropKind.Acrylic, true)]
    [InlineData(GlassTier.Medium, BackdropKind.Mica, true)]
    [InlineData(GlassTier.Low, BackdropKind.None, false)]
    public void TiersChooseBackdropAndBlur(GlassTier tier, BackdropKind backdrop, bool blurs) => WithEnv(true, false, true, GlassTier.High, () =>
    {
        var s = GlassState.Resolve(Glass(tier.ToString()));
        Assert.True(s.Active);
        Assert.Equal(tier, s.Tier);
        Assert.Equal(backdrop, s.Backdrop);
        Assert.Equal(blurs, s.BlurPx > 0);
        if (tier == GlassTier.Low) { Assert.Equal(0, s.Shadow); Assert.Equal(0, s.Rim); }
        if (tier == GlassTier.Medium) Assert.Equal(12, s.BlurPx);
    });

    [Fact]
    public void ExplicitTierIsCappedByTheMachine() => WithEnv(true, false, true, GlassTier.Low, () =>
    {
        Assert.Equal(GlassTier.Low, GlassState.Resolve(Glass("High")).Tier);
        Assert.Equal(GlassTier.Low, GlassState.Resolve(Glass("Auto")).Tier);
    });

    [Fact]
    public void OlderWindowsGetPanelsButNoSystemBackdrop() => WithEnv(true, false, false, GlassTier.High, () =>
    {
        var s = GlassState.Resolve(Glass());
        Assert.True(s.Active);
        Assert.Equal(BackdropKind.None, s.Backdrop);
    });

    // ---- tokens / contrast
    [Theory]
    [InlineData("dark", "#FF0000")]
    [InlineData("dark", "#FFFFFF")]
    [InlineData("light", "#000000")]
    [InlineData("light", "#FFE000")]
    [InlineData("midnight", "#00BCD4")]
    [InlineData("dawn", "#8000FF")]
    [InlineData("contrast", "#FFDD00")]
    public void GlassTextKeepsReadableContrast(string baseName, string tint) => WithEnv(true, false, true, GlassTier.High, () =>
    {
        var settings = new GlassSettings { Mode = "Glass", BaseTheme = baseName, TintColor = tint, Intensity = 100 };
        var theme = new GlassTheme(OpsisThemes.TryGet(baseName)!, settings, GlassState.Resolve(settings));
        Assert.True(Contrast.Ratio(theme.Text, theme.Surface) >= 4.5, $"text/surface {baseName} {tint}");
        Assert.True(Contrast.Ratio(theme.Text, theme.Background) >= 4.5, $"text/background {baseName} {tint}");
        Assert.True(Contrast.Ratio(theme.TextMuted, theme.Surface) >= 4.5, $"muted/surface {baseName} {tint}");
        Assert.True(Contrast.Ratio(theme.OnAccent, theme.Accent) >= 3.0);
    });

    [Fact]
    public void IntensityZeroKeepsTheBasePaletteAndAccentOverrideWins() => WithEnv(true, false, true, GlassTier.High, () =>
    {
        var settings = new GlassSettings { Mode = "Glass", Intensity = 0, AccentColor = "#112233" };
        var theme = new GlassTheme(OpsisPalette.Dark, settings, GlassState.Resolve(settings));
        Assert.Equal(OpsisPalette.Dark.Surface, theme.Surface);
        Assert.Equal(Color.FromArgb(0x11, 0x22, 0x33), theme.Accent);
    });

    [Fact]
    public void ContrastRatioKnownValues()
    {
        Assert.Equal(21.0, Contrast.Ratio(Color.Black, Color.White), 1);
        Assert.Equal(1.0, Contrast.Ratio(Color.Gray, Color.Gray), 3);
    }

    // ---- manager: live apply, no restart
    [Fact]
    public void ManagerAppliesLiveAndRaisesChanged() => WithEnv(true, false, true, GlassTier.High, () =>
    {
        var themeChanged = 0; var managerChanged = 0;
        void T() => themeChanged++; void M() => managerChanged++;
        OpsisTheme.Changed += T; GlassManager.Changed += M;
        try
        {
            GlassManager.Apply(Glass());
            Assert.IsAssignableFrom<IGlassTheme>(OpsisTheme.Current);
            Assert.True(GlassManager.State.Active);
            GlassManager.Apply(new GlassSettings { Mode = "Solid" });
            Assert.IsNotAssignableFrom<IGlassTheme>(OpsisTheme.Current);
            Assert.True(themeChanged >= 2 && managerChanged >= 2);
        }
        finally { OpsisTheme.Changed -= T; GlassManager.Changed -= M; GlassManager.Apply(new GlassSettings()); }
    });

    [Fact]
    public void ControlsReadTheGlassRadiusWhenGlassIsOn() => WithEnv(true, false, true, GlassTier.High, () =>
    {
        try
        {
            GlassManager.Apply(new GlassSettings { Mode = "Solid" });
            Assert.Equal(7, FlatDraw.Radius(7));
            GlassManager.Apply(new GlassSettings { Mode = "Glass", CornerRadius = 14 });
            Assert.Equal(14, FlatDraw.Radius(7));
            Assert.NotNull(FlatDraw.Glass);
        }
        finally { GlassManager.Apply(new GlassSettings()); }
    });

    [Fact]
    public void GlassSettingsRoundTripAndSectionResets()
    {
        var s = new GlassSettings { Mode = "Glass", TintColor = "#112233", AccentColor = "#445566", Intensity = 90, Blur = 5, CornerRadius = 20, RimLight = 10, Shadow = 80, Tier = "Medium" };
        var back = JsonSerializer.Deserialize<GlassSettings>(JsonSerializer.Serialize(s))!;
        Assert.Equal(s.TintColor, back.TintColor); Assert.Equal(90, back.Intensity); Assert.Equal("Medium", back.Tier);
        s.ResetColors();
        Assert.Equal("#00BCD4", s.TintColor); Assert.Null(s.AccentColor); Assert.Equal(40, s.Intensity);
        Assert.Equal(20, s.CornerRadius); // effects untouched
        s.ResetEffects();
        Assert.Equal(24, s.Blur); Assert.Equal("Auto", s.Tier);
        Assert.Equal("Glass", s.Mode); // the choice itself is not part of either reset
    }

    [Fact]
    public void SignaturePresetUsesExistingGlassPolicyAndContrast() => WithEnv(true, false, true, GlassTier.High, () =>
    {
        var settings = GlassSettings.CreateSignature();
        Assert.Same(OpsisThemes.SignatureGlass, OpsisThemes.TryGet(settings.BaseTheme));
        var state = GlassState.Resolve(settings);
        Assert.True(state.Active);
        Assert.Equal(BackdropKind.Acrylic, state.Backdrop);
        var theme = new GlassTheme(OpsisThemes.SignatureGlass, settings, state);
        Assert.True(Contrast.Ratio(theme.Text, theme.Surface) >= 4.5);
        Assert.True(Contrast.Ratio(theme.OnAccent, theme.Accent) >= 4.5);
        settings.ReducedEffects = true;
        Assert.False(GlassState.Resolve(settings).Active);
    });

    [Fact]
    public void InvalidNumericTierCannotBypassMachinePolicy() => WithEnv(true, false, true, GlassTier.Medium, () =>
    {
        Assert.Equal(GlassTier.Medium, GlassState.Resolve(Glass("-99")).Tier);
        Assert.Equal(GlassTier.Medium, GlassState.Resolve(Glass("99")).Tier);
    });

    [Fact]
    public void LayeredFormDoesNotEnableSystemBackdrop() => WithEnv(true, false, true, GlassTier.High, () => Sta.Run(() =>
    {
        var calls = new List<int>();
        GlassBackdrop.Recorder = (_, a, v) => { if (a == 38) calls.Add(v); };
        try
        {
            using var form = new Form { TransparencyKey = Color.Magenta };
            var original = form.BackColor;
            Assert.False(GlassBackdrop.Apply(form, GlassState.Resolve(Glass()), true));
            Assert.Empty(calls); // no owned backdrop to remove
            Assert.Equal(original, form.BackColor);
        }
        finally { GlassBackdrop.Recorder = null; }
    }));

    [Fact]
    public void RuntimeCeilingsOverrideExplicitHighTier() => WithEnv(true, false, true, GlassTier.High, () =>
    {
        try
        {
            GlassEnvironment.RuntimeLimitsProvider = () => new(BatterySaver: true);
            Assert.Equal(GlassTier.Low, GlassState.Resolve(Glass("High")).Tier);
            Assert.Equal(BackdropKind.None, GlassState.Resolve(Glass("High")).Backdrop);
            GlassEnvironment.RuntimeLimitsProvider = () => new(Fullscreen: true);
            Assert.Equal(GlassTier.Low, GlassState.Resolve(Glass("High")).Tier);
            GlassEnvironment.RuntimeLimitsProvider = () => new(GpuUnavailable: true);
            Assert.Equal(GlassTier.Medium, GlassState.Resolve(Glass("High")).Tier);
            GlassEnvironment.RuntimeLimitsProvider = () => new(Locked: true);
            Assert.Equal(GlassOffReason.SessionUnavailable, GlassState.Resolve(Glass()).Reason);
            GlassEnvironment.RuntimeLimitsProvider = () => throw new InvalidOperationException();
            Assert.False(GlassState.Resolve(Glass()).Active);
            GlassEnvironment.RuntimeLimitsProvider = () => new();
            Assert.Equal(GlassTier.High, GlassState.Resolve(Glass()).Tier);
        }
        finally { GlassEnvironment.RuntimeLimitsProvider = null; }
    });

    [Fact]
    public void RunningAnimationHonorsReducedMotion() => Sta.Run(() =>
    {
        var old = OpsisMotion.EnabledOverride;
        var tween = new Tween();
        try
        {
            OpsisMotion.EnabledOverride = true;
            tween.Loop(100, true, .25f);
            Assert.True(tween.Running);
            OpsisMotion.Step(225);
            Assert.InRange(tween.Value, .57f, .59f);
            OpsisMotion.EnabledOverride = false;
            OpsisMotion.Step(16);
            Assert.False(tween.Running);
            Assert.Equal(.25f, tween.Value);
        }
        finally { tween.Stop(); OpsisMotion.EnabledOverride = old; }
    });

    [Fact]
    public void SmallRoundedControlsKeepValidGeometry() => Sta.Run(() =>
    {
        using var shape = FlatDraw.Rounded(new Rectangle(0, 0, 4, 3), 36);
        var bounds = shape.GetBounds();
        Assert.InRange(bounds.Width, 0f, 4.01f);
        Assert.InRange(bounds.Height, 0f, 3.01f);
    });

    // ---- backdrop
    [Theory]
    [InlineData(GlassTier.High, 3)]
    [InlineData(GlassTier.Medium, 2)]
    [InlineData(GlassTier.Low, 1)]
    public void BackdropAttributeFollowsTheTier(GlassTier tier, int expected) => WithEnv(true, false, true, GlassTier.High, () => Sta.Run(() =>
    {
        var calls = new List<(int Attr, int Value)>();
        GlassBackdrop.Recorder = (_, a, v) => calls.Add((a, v));
        try
        {
            using var form = new Form { ShowInTaskbar = false };
            var original = form.BackColor;
            var state = GlassState.Resolve(Glass(tier.ToString()));
            var on = GlassBackdrop.Apply(form, state, dark: true);
            if (expected == 1) Assert.DoesNotContain(calls, c => c.Attr == 38);
            else Assert.Equal(expected, calls.Last(c => c.Attr == 38).Value);
            Assert.Equal(1, calls.Last(c => c.Attr == 20).Value);
            Assert.Equal(expected != 1, on);
            if (on) Assert.Equal(Color.Black, form.BackColor);
            GlassBackdrop.Apply(form, GlassState.Resolve(new GlassSettings { Mode = "Solid" }), dark: false);
            if (expected == 1) Assert.DoesNotContain(calls, c => c.Attr == 38);
            else Assert.Equal(1, calls.Last(c => c.Attr == 38).Value);
            Assert.Equal(original, form.BackColor);
        }
        finally { GlassBackdrop.Recorder = null; }
    }));

    [Fact]
    public void AttachedWindowsFollowApplyAndDetachOnDispose() => WithEnv(true, false, true, GlassTier.High, () => Sta.Run(() =>
    {
        var last = -1;
        GlassBackdrop.Recorder = (_, a, v) => { if (a == 38) last = v; };
        try
        {
            var form = new Form { ShowInTaskbar = false };
            GlassManager.Apply(new GlassSettings { Mode = "Solid" });
            GlassManager.Attach(form);
            var before = GlassManager.AttachedCount;
            Assert.Equal(-1, last); // inactive owner must not blindly clear a DWM attribute
            GlassManager.Apply(Glass());
            Assert.Equal(3, last);
            form.Dispose();
            Assert.Equal(before - 1, GlassManager.AttachedCount);
        }
        finally { GlassBackdrop.Recorder = null; GlassManager.Apply(new GlassSettings()); }
    }));

    [Fact]
    public void PrimaryAndSecondaryShareOneMaterialOwner() => WithEnv(true, false, true, GlassTier.High, () => Sta.Run(() =>
    {
        var writes = new List<int>();
        GlassBackdrop.Recorder = (_, a, v) => { if (a == 38) writes.Add(v); };
        try
        {
            using var form = new Form { BackColor = Color.White };
            _ = form.Handle;
            Assert.True(GlassBackdrop.ApplySecondary(form, true));
            Assert.True(GlassBackdrop.Apply(form, GlassState.Resolve(Glass("Medium")), true));
            Assert.False(GlassBackdrop.ApplySecondary(form, false));
            Assert.Equal(new[] { 3, 2 }, writes);
            Assert.False(GlassBackdrop.Apply(form, GlassState.Resolve(new GlassSettings()), false));
            Assert.Equal(new[] { 3, 2, 1 }, writes);
            Assert.Equal(Color.White, form.BackColor);
        }
        finally { GlassBackdrop.Recorder = null; }
    }));

    [Fact]
    public void PrimaryRespectsForeignMaterialAndMissingReadback() => WithEnv(true, false, true, GlassTier.High, () => Sta.Run(() =>
    {
        var writes = new List<int>();
        int? observed = 4;
        GlassBackdrop.Recorder = (_, a, v) => { if (a == 38) { writes.Add(v); observed = v; } };
        GlassBackdrop.ReadOverride = _ => observed;
        try
        {
            using var form = new Form { BackColor = Color.White };
            var state = GlassState.Resolve(Glass());
            Assert.False(GlassBackdrop.Apply(form, state, true));
            observed = null;
            Assert.False(GlassBackdrop.Apply(form, state, true));
            Assert.Empty(writes);
            Assert.Equal(Color.White, form.BackColor);
            observed = 0;
            Assert.True(GlassBackdrop.Apply(form, state, true));
            observed = 4; // another owner changed the material
            Assert.False(GlassBackdrop.Apply(form, state, true));
            Assert.False(GlassBackdrop.Apply(form, GlassState.Resolve(new GlassSettings()), false));
            Assert.Equal(new[] { 3 }, writes);
            Assert.Equal(Color.White, form.BackColor);
        }
        finally { GlassBackdrop.ReadOverride = null; GlassBackdrop.Recorder = null; }
    }));

    [Fact]
    public void StaleGlassStateCannotBypassLivePowerAndSessionCeilings() => WithEnv(true, false, true, GlassTier.High, () => Sta.Run(() =>
    {
        var oldLimits = GlassEnvironment.RuntimeLimitsProvider;
        var writes = new List<int>();
        GlassBackdrop.Recorder = (_, a, v) => { if (a == 38) writes.Add(v); };
        try
        {
            GlassEnvironment.RuntimeLimitsProvider = () => new();
            using var form = new Form { BackColor = Color.White };
            var stale = GlassState.Resolve(Glass());
            Assert.True(GlassBackdrop.Apply(form, stale, true));
            GlassEnvironment.RuntimeLimitsProvider = () => new(GpuUnavailable: true);
            Assert.True(GlassBackdrop.Apply(form, stale, true));
            GlassEnvironment.RuntimeLimitsProvider = () => new(Locked: true);
            Assert.False(GlassBackdrop.Apply(form, stale, true));
            Assert.Equal(new[] { 3, 2, 1 }, writes);
            Assert.Equal(Color.White, form.BackColor);
        }
        finally { GlassEnvironment.RuntimeLimitsProvider = oldLimits; GlassBackdrop.Recorder = null; }
    }));

    [Fact]
    public void SecondaryMaterialHonorsLivePowerCeiling() => WithEnv(true, false, true, GlassTier.High, () => Sta.Run(() =>
    {
        var oldLimits = GlassEnvironment.RuntimeLimitsProvider;
        var writes = new List<int>();
        GlassBackdrop.Recorder = (_, a, v) => { if (a == 38) writes.Add(v); };
        try
        {
            using var form = new Form();
            _ = form.Handle;
            GlassEnvironment.RuntimeLimitsProvider = () => new(GpuUnavailable: true);
            Assert.True(GlassBackdrop.ApplySecondary(form, true));
            GlassEnvironment.RuntimeLimitsProvider = () => new(BatterySaver: true);
            Assert.False(GlassBackdrop.ApplySecondary(form, true));
            Assert.Equal(new[] { 2, 1 }, writes);
        }
        finally { GlassEnvironment.RuntimeLimitsProvider = oldLimits; GlassBackdrop.Recorder = null; }
    }));

    [Fact]
    public void QueuedWindowRefreshCannotTouchReattachedOwner() => WithEnv(true, false, true, GlassTier.High, () => Sta.Run(() =>
    {
        int writes = 0;
        GlassBackdrop.Recorder = (_, _, _) => writes++;
        using var form = new Form();
        try
        {
            GlassManager.Apply(Glass());
            GlassManager.Attach(form);
            Task.Run(() => GlassManager.RefreshAttachedWindow(form)).GetAwaiter().GetResult();
            GlassManager.Detach(form);
            GlassManager.Attach(form);
            int afterReattach = writes;
            Application.DoEvents();
            Assert.Equal(afterReattach, writes);
            GlassManager.Detach(form);
        }
        finally { GlassManager.Detach(form); GlassBackdrop.Recorder = null; GlassManager.Apply(new GlassSettings()); }
    }));

    [Fact]
    public void CaptionUsesSharedLeaseAndTracksDpiExtentWithoutRewritingMaterial() => WithEnv(true, false, true, GlassTier.High, () => Sta.Run(() =>
    {
        var writes = new List<int>();
        var extents = new List<int>();
        GlassBackdrop.Recorder = (_, a, v) => { if (a == 38) writes.Add(v); };
        GlassBackdrop.ExtendOverride = (_, extent) => { extents.Add(extent); return true; };
        try
        {
            using var form = new Form { BackColor = Color.White };
            _ = form.Handle;
            Assert.True(GlassBackdrop.ApplyCaption(form, 3, 32));
            Assert.True(GlassBackdrop.ApplyCaption(form, 3, 48));
            Assert.False(GlassBackdrop.ApplySecondary(form, true));
            Assert.False(GlassBackdrop.Apply(form, GlassState.Resolve(Glass()), true));
            Assert.Equal(Color.White, form.BackColor); // caption painting belongs to the host
            Assert.False(GlassBackdrop.ApplyCaption(form, null, 0));
            Assert.Equal(new[] { 3, 1 }, writes);
            Assert.Equal(new[] { 32, 48, 0 }, extents);
            Assert.True(GlassBackdrop.ApplySecondary(form, true));
        }
        finally { GlassBackdrop.ExtendOverride = null; GlassBackdrop.Recorder = null; }
    }));

    [Fact]
    public void RejectedCaptionExtentRollsBackOwnedMaterial() => WithEnv(true, false, true, GlassTier.High, () => Sta.Run(() =>
    {
        var writes = new List<int>();
        GlassBackdrop.Recorder = (_, a, v) => { if (a == 38) writes.Add(v); };
        GlassBackdrop.ExtendOverride = (_, _) => false;
        try
        {
            using var form = new Form { BackColor = Color.White };
            _ = form.Handle;
            Assert.False(GlassBackdrop.ApplyCaption(form, 3, 32));
            Assert.Equal(new[] { 3, 1 }, writes);
            Assert.Equal(Color.White, form.BackColor);
            Assert.Throws<ArgumentOutOfRangeException>(() => GlassBackdrop.ApplyCaption(form, 3, 1025));
        }
        finally { GlassBackdrop.ExtendOverride = null; GlassBackdrop.Recorder = null; }
    }));

    [Fact]
    public void CaptionDoesNotReportForeignMaterialAfterFrameExtension() => WithEnv(true, false, true, GlassTier.High, () => Sta.Run(() =>
    {
        int? observed = 1;
        var writes = new List<int>();
        var extents = new List<int>();
        GlassBackdrop.Recorder = (_, a, v) => { if (a == 38) { writes.Add(v); observed = v; } };
        GlassBackdrop.ReadOverride = _ => observed;
        GlassBackdrop.ExtendOverride = (_, extent) =>
        {
            extents.Add(extent);
            if (extent != 0) observed = 4;
            return true;
        };
        try
        {
            using var form = new Form { BackColor = Color.White };
            _ = form.Handle;
            Assert.False(GlassBackdrop.ApplyCaption(form, 3, 32));
            Assert.Equal(new[] { 32, 0 }, extents);
            Assert.False(GlassBackdrop.ApplyCaption(form, null, 0));
            Assert.Equal(new[] { 3 }, writes);
            Assert.Equal(4, observed);
            Assert.Equal(Color.White, form.BackColor);
        }
        finally { GlassBackdrop.ExtendOverride = null; GlassBackdrop.ReadOverride = null; GlassBackdrop.Recorder = null; }
    }));

    [Fact]
    public void PrimaryRestoresForegroundWhenBackColorCallbackChangesMaterial() => WithEnv(true, false, true, GlassTier.High, () => Sta.Run(() =>
    {
        int? observed = 1;
        var writes = new List<int>();
        var extents = new List<int>();
        GlassBackdrop.Recorder = (_, a, v) => { if (a == 38) { writes.Add(v); observed = v; } };
        GlassBackdrop.ReadOverride = _ => observed;
        GlassBackdrop.ExtendOverride = (_, extent) => { extents.Add(extent); return true; };
        try
        {
            using var form = new Form { BackColor = Color.White };
            form.BackColorChanged += (_, _) => { if (form.BackColor == Color.Black) observed = 4; };
            Assert.False(GlassBackdrop.Apply(form, GlassState.Resolve(Glass()), true));
            Assert.Equal(Color.White, form.BackColor);
            Assert.Equal(new[] { -1, 0 }, extents);
            Assert.False(GlassBackdrop.Apply(form, GlassState.Resolve(new GlassSettings()), false));
            Assert.Equal(new[] { 3 }, writes);
            Assert.Equal(4, observed);
        }
        finally { GlassBackdrop.ExtendOverride = null; GlassBackdrop.ReadOverride = null; GlassBackdrop.Recorder = null; }
    }));

    // ---- panel
    [Fact]
    public void GlassPanelPaintsBuildsOneBoundedBlurAndDisposesIt() => WithEnv(true, false, true, GlassTier.High, () => Sta.Run(() =>
    {
        try
        {
            GlassManager.Apply(Glass());
            using var panel = new GlassPanel { Size = new Size(240, 120) };
            panel.CreateControl();
            Thread.Sleep(250); Application.DoEvents(); // the resize debounce (no blur rebuild while resizing) has to expire
            using var bmp = new Bitmap(240, 120);
            panel.DrawToBitmap(bmp, new Rectangle(0, 0, 240, 120));
            Assert.True(panel.HasCachedBlur);
            panel.Backdrop = bmp; // a new backdrop drops the cache
            Assert.False(panel.HasCachedBlur);
            GlassManager.Apply(new GlassSettings { Mode = "Solid" });
            panel.DrawToBitmap(bmp, new Rectangle(0, 0, 240, 120)); // solid: plain fill, still paints
        }
        finally { GlassManager.Apply(new GlassSettings()); }
    }));

    [Fact]
    public void GlassFlyoutAndFlatControlsPaintInGlass() => WithEnv(true, false, true, GlassTier.High, () => Sta.Run(() =>
    {
        try
        {
            GlassManager.Apply(Glass());
            foreach (Control c in new Control[] { new FlatButton { Text = "OK" }, new FlatComboBox { Width = 160, Height = 32 }, new FlatToggle { Text = "t" }, new FlatCheckBox { Text = "c" }, new FlatSlider { Width = 160, Height = 30 }, new FlatTabs { Width = 200, Height = 32 } })
            {
                using (c)
                {
                    c.CreateControl();
                    using var bmp = new Bitmap(Math.Max(1, c.Width), Math.Max(1, c.Height));
                    c.DrawToBitmap(bmp, new Rectangle(Point.Empty, bmp.Size));
                }
            }
            using var fly = new GlassPanel { Size = new Size(100, 40), Flyout = true };
            fly.CreateControl();
            using var b2 = new Bitmap(100, 40);
            fly.DrawToBitmap(b2, new Rectangle(0, 0, 100, 40));
        }
        finally { GlassManager.Apply(new GlassSettings()); }
    }));

    // ---- spacing scale
    [Fact]
    public void SpacingScaleIsMonotonicAndFollowsDpi() => Sta.Run(() =>
    {
        using var c = new Panel();
        var steps = Enumerable.Range(0, 7).Select(i => SettingsMetrics.Space(i, c)).ToArray();
        Assert.Equal(0, steps[0]);
        for (var i = 1; i < steps.Length; i++) Assert.True(steps[i] > steps[i - 1]);
        var scale = c.DeviceDpi / 96f;
        Assert.Equal((int)Math.Round(16 * scale), SettingsMetrics.Space(4, c));
        Assert.True(SettingsMetrics.MinRowHeight(c) >= (int)Math.Round(48 * scale));
    });

    // ---- row / card / page layout: nothing clipped at any width
    private static SettingsRow WideRow(string title, int editorWidth, string description = "One short line of help")
    {
        var button = new FlatButton { AutoSize = false, Width = editorWidth, Height = 34, Text = "Editor" };
        return new SettingsRow { Title = title, Description = description, Editor = button };
    }

    [Theory]
    [InlineData(260)] [InlineData(320)] [InlineData(420)] [InlineData(640)] [InlineData(900)] [InlineData(1400)]
    public void RowKeepsEditorAndTextInsideAtAnyWidth(int width) => Sta.Run(() =>
    {
        using var row = WideRow("A rather long setting title that needs room", 300);
        row.Width = width;
        var h = row.LayoutFor(width);
        Assert.True(h >= SettingsMetrics.MinRowHeight(row));
        var editor = row.Editor!;
        Assert.True(editor.Left >= 0 && editor.Right <= width, $"editor {editor.Left}..{editor.Right} in {width}");
        foreach (Control c in row.Controls) Assert.True(c.Right <= width && c.Bottom <= h + 1, $"{c.GetType().Name} {c.Right}x{c.Bottom} in {width}x{h}");
    });

    [Theory]
    [InlineData(0, false)] [InlineData(1, true)] [InlineData(16, false)]
    [InlineData(32, true)] [InlineData(48, false)] [InlineData(80, true)]
    public void RowUsesActualWidthDuringNarrowDockTransitions(int width, bool rtl) => Sta.Run(() =>
    {
        using var row = WideRow("A long title", 300);
        row.RightToLeft = rtl ? RightToLeft.Yes : RightToLeft.No;
        var height = row.LayoutFor(width);
        foreach (Control child in row.Controls)
        {
            Assert.True(child.Left >= 0 && child.Right <= width, $"{child.GetType().Name}: {child.Bounds} at {width}");
            Assert.True(child.Top >= 0 && child.Bottom <= height);
        }
        // A temporary collapse must not remove the editor or permanently hide labels.
        row.LayoutFor(640);
        Assert.Same(row, row.Editor!.Parent);
        foreach (var label in row.Controls.OfType<Label>())
            Assert.True(label.Width > 0 && label.Height > 0);
    });

    [Fact]
    public void NarrowRowStacksTheEditorUnderTheText() => Sta.Run(() =>
    {
        using var row = WideRow("Title", 300);
        var narrow = row.LayoutFor(300);
        var editorTopNarrow = row.Editor!.Top;
        var wide = row.LayoutFor(1000);
        Assert.True(editorTopNarrow > row.Controls.OfType<Label>().First().Top);
        Assert.True(narrow > wide, "stacked row is taller");
        Assert.True(row.Editor.Right <= 1000 && row.Editor.Left > 400, "wide: editor on the right");
    });

    [Fact]
    public void RtlRowMirrorsAndStaysInside() => Sta.Run(() =>
    {
        using var row = WideRow("Title", 200);
        row.RightToLeft = RightToLeft.Yes;
        row.LayoutFor(800);
        Assert.True(row.Editor!.Left >= 0 && row.Editor.Left < 100, "editor on the left in RTL");
    });

    private static SettingsPage BuildPage(int width, int height = 600)
    {
        var page = new SettingsPage { Size = new Size(width, height) };
        page.CreateControl();
        for (var c = 0; c < 4; c++)
        {
            var card = new SettingsCard { Title = "Card " + c, Description = "About the card", ShowReset = c == 1 };
            for (var r = 0; r < 4; r++) card.Add(WideRow($"Setting {c}.{r}", 280 + r * 20));
            var adv = new AdvancedSection();
            adv.Add(WideRow($"Advanced {c}", 260));
            card.Add(adv);
            page.AddCard(card);
        }
        page.DoLayoutPage();
        return page;
    }

    [Theory]
    [InlineData(360)] [InlineData(520)] [InlineData(800)] [InlineData(1280)] [InlineData(1920)]
    public void PageHasNoHorizontalOverflowAndEveryChildInsideTheCard(int width) => Sta.Run(() =>
    {
        using var page = BuildPage(width);
        Assert.Equal(0, page.AutoScrollMinSize.Width);
        foreach (var card in page.Cards)
        {
            Assert.True(card.Left >= 0 && card.Right <= page.ClientSize.Width, $"card {card.Left}..{card.Right} in {page.ClientSize.Width}");
            foreach (var row in card.AllRows.Where(r => r.Visible))
                Assert.True(row.Right <= card.Width + 1, $"row {row.Right} in card {card.Width}");
            foreach (var item in card.Controls.OfType<FlatButton>()) Assert.True(item.Right <= card.Width, "reset button inside the card");
        }
        Assert.True(page.AutoScrollMinSize.Height > 0);
    });

    [Fact]
    public void AdvancedSectionIsCollapsedUntilOpened() => Sta.Run(() =>
    {
        using var page = BuildPage(800);
        var card = page.Cards[0];
        var adv = card.Items.OfType<AdvancedSection>().Single();
        var collapsed = card.LayoutFor(700);
        Assert.False(adv.Expanded);
        Assert.False(adv.Rows[0].Visible);
        adv.Expanded = true;
        var open = card.LayoutFor(700);
        Assert.True(adv.Rows[0].Visible);
        Assert.True(open > collapsed);
    });

    [Fact]
    public void OpeningAdvancedSectionRelaysOutThePageByItself() => Sta.Run(() =>
    {
        using var page = BuildPage(800);
        var card = page.Cards[0];
        var adv = card.Items.OfType<AdvancedSection>().Single();
        var before = card.Height; var minBefore = page.AutoScrollMinSize.Height;
        adv.Expanded = true; // what the header click does: no manual layout call
        Assert.True(card.Height > before, "card grows");
        Assert.True(adv.Rows[0].Visible);
        Assert.True(page.AutoScrollMinSize.Height > minBefore, "page scroll height grows");
    });

    [Fact]
    public void SectionResetButtonRaisesTheEvent() => Sta.Run(() =>
    {
        using var page = BuildPage(800);
        var card = page.Cards[1];
        var raised = 0;
        card.ResetRequested += (_, _) => raised++;
        card.Controls.OfType<FlatButton>().Single().PerformClick();
        Assert.Equal(1, raised);
    });

    // ---- search
    [Fact]
    public void SearchFiltersRowsOpensAdvancedAndRestores() => Sta.Run(() =>
    {
        using var page = new SettingsPage { Size = new Size(800, 600) };
        page.CreateControl();
        var card = new SettingsCard { Title = "Display" };
        var cafe = new SettingsRow { Title = "Café mode", Description = "warm colours" };
        cafe.Keywords.Add("coffee");
        card.Add(cafe);
        card.Add(new SettingsRow { Title = "Brightness", Description = "screen" });
        var adv = new AdvancedSection();
        var hidden = new SettingsRow { Title = "Gamma ramp", Description = "advanced" };
        adv.Add(hidden);
        card.Add(adv);
        var other = new SettingsCard { Title = "Sound" };
        other.Add(new SettingsRow { Title = "Volume" });
        page.AddCard(card); page.AddCard(other);

        Assert.Equal(1, page.ApplyFilter("cafe"));          // accent and case insensitive
        Assert.Equal(1, page.ApplyFilter("COFFEE"));        // keywords
        Assert.False(other.Visible);                         // card without a match disappears
        Assert.Equal(1, page.ApplyFilter("gamma"));
        Assert.True(adv.Expanded);                           // the advanced group opens for a match inside it
        Assert.Equal(0, page.ApplyFilter("zzzz"));
        Assert.True(page.Controls.OfType<Label>().Any(l => l.Visible && l.Text.Length > 0), "no-match message shown");
        Assert.Equal(4, page.ApplyFilter(""));               // everything back
        Assert.True(other.Visible);
    });

    [Fact]
    public void CardTitleMatchShowsAllItsRows() => Sta.Run(() =>
    {
        using var page = new SettingsPage { Size = new Size(800, 600) };
        page.CreateControl();
        var card = new SettingsCard { Title = "Sound" };
        card.Add(new SettingsRow { Title = "Volume" });
        card.Add(new SettingsRow { Title = "Balance" });
        page.AddCard(card);
        Assert.Equal(2, page.ApplyFilter("sound"));
    });

    // ---- UI scale
    [Fact]
    public void UiScaleScalesFromTheOriginalAndNeverCompounds() => Sta.Run(() =>
    {
        using var form = new Form { Font = new Font("Segoe UI", 10f) };
        var label = new Label { Font = new Font("Segoe UI", 12f, FontStyle.Bold), Text = "x" };
        form.Controls.Add(label);
        UiScale.Apply(form, 150);
        Assert.Equal(18f, label.Font.Size, 0.1);
        Assert.Equal(FontStyle.Bold, label.Font.Style);
        UiScale.Apply(form, 125);
        Assert.Equal(15f, label.Font.Size, 0.1);
        UiScale.Apply(form, 100);
        Assert.Equal(12f, label.Font.Size, 0.1);
        Assert.Equal(10f, form.Font.Size, 0.1);
    });

    // ---- window memory
    private static (string, Rectangle)[] Screens() => new[] { ("\\\\.\\DISPLAY1", new Rectangle(0, 0, 1920, 1040)), ("\\\\.\\DISPLAY2", new Rectangle(1920, 0, 1280, 984)) };

    [Fact]
    public void WindowMemoryRestoresPerScreenAndClamps()
    {
        var data = new WindowMemoryData { LastScreen = "\\\\.\\DISPLAY2" };
        data.ByScreen["\\\\.\\DISPLAY2"] = new WindowPlacement { Screen = "\\\\.\\DISPLAY2", X = 2000, Y = 100, Width = 900, Height = 700 };
        data.ByScreen["\\\\.\\DISPLAY1"] = new WindowPlacement { Screen = "\\\\.\\DISPLAY1", X = 50, Y = 50, Width = 3000, Height = 2000, Maximized = true };
        var fit = WindowMemory.Fit(data, Screens());
        Assert.Equal(new Rectangle(2000, 100, 900, 700), fit!.Value.Bounds);

        data.LastScreen = "\\\\.\\DISPLAY1";
        var big = WindowMemory.Fit(data, Screens())!.Value;
        Assert.True(big.Maximized);
        Assert.True(big.Bounds.Width <= 1920 && big.Bounds.Height <= 1040, "limited to the working area");
    }

    [Fact]
    public void WindowMemoryFallsBackWhenTheScreenIsGone()
    {
        var data = new WindowMemoryData { LastScreen = "\\\\.\\DISPLAY3" };
        data.ByScreen["\\\\.\\DISPLAY3"] = new WindowPlacement { Screen = "\\\\.\\DISPLAY3", X = 5000, Y = 0, Width = 800, Height = 600 };
        Assert.Null(WindowMemory.Fit(data, Screens())); // unknown screen only: let Windows place it
        data.ByScreen["\\\\.\\DISPLAY1"] = new WindowPlacement { Screen = "\\\\.\\DISPLAY1", X = 10, Y = 10, Width = 800, Height = 600 };
        Assert.Equal(new Rectangle(10, 10, 800, 600), WindowMemory.Fit(data, Screens())!.Value.Bounds); // another known screen
        data.ByScreen["\\\\.\\DISPLAY1"].X = 9000; // saved off-screen
        Assert.True(WindowMemory.Fit(data, Screens())!.Value.Bounds.Right <= 1920);
    }

    [Fact]
    public void WindowMemoryHonoursAMinimumSize()
    {
        var data = new WindowMemoryData { LastScreen = "\\\\.\\DISPLAY1" };
        data.ByScreen["\\\\.\\DISPLAY1"] = new WindowPlacement { X = 0, Y = 0, Width = 300, Height = 200 };
        var b = WindowMemory.Fit(data, Screens(), new Size(800, 600))!.Value.Bounds;
        Assert.Equal(new Size(800, 600), b.Size);
    }

    // ---- the shared Theme page
    [Fact]
    public void ThemePageAppliesLiveAndResetsOnlyItsSection() => WithEnv(true, false, true, GlassTier.High, () => Sta.Run(() =>
    {
        try
        {
            var settings = new GlassSettings();
            using var page = new GlassSettingsPage(settings) { Size = new Size(700, 600) };
            page.CreateControl();
            var changed = 0;
            page.SettingsChanged += (_, _) => changed++;
            var combos = AllControls(page).OfType<FlatComboBox>().ToList();
            var mode = combos[0];
            mode.SelectedIndex = 1; // Glass
            Assert.Equal("Glass", settings.Mode);
            Assert.True(GlassManager.State.Active);
            Assert.IsAssignableFrom<IGlassTheme>(OpsisTheme.Current);
            Assert.True(changed >= 1);

            settings.Intensity = 77; settings.CornerRadius = 20;
            page.Load();
            var resets = AllControls(page).OfType<FlatButton>().Where(b => b.Text == OpsisStrings.T("ui.reset") && b.Visible).ToList();
            Assert.Equal(2, resets.Count); // colours and effects each have their own
            resets[0].PerformClick();
            Assert.Equal(40, settings.Intensity);
            Assert.Equal(20, settings.CornerRadius);
            Assert.Equal("Glass", settings.Mode);

            mode.SelectedIndex = 0;
            Assert.False(GlassManager.State.Active);

            // Glass is requested but Windows has transparency off: the page explains why instead of silently doing nothing
            GlassEnvironment.TransparencyEnabledOverride = () => false;
            mode.SelectedIndex = 1;
            Assert.False(GlassManager.State.Active);
            Assert.Contains(AllControls(page).OfType<Label>(), l => l.Text == OpsisStrings.T("ui.theme.offTransparency"));
        }
        finally { GlassManager.Apply(new GlassSettings()); }
    }));

    private static IEnumerable<Control> AllControls(Control root)
    {
        foreach (Control c in root.Controls) { yield return c; foreach (var d in AllControls(c)) yield return d; }
    }

    // ---- strings used by the new components exist in every language
    [Fact]
    public void NewComponentKeysExistInEveryLanguage()
    {
        var keys = new[] { "ui.advanced", "ui.more", "ui.uiScale", "ui.theme.title", "ui.theme.mode", "ui.theme.solid", "ui.theme.glass", "ui.theme.colors", "ui.theme.tint",
            "ui.theme.accent", "ui.theme.intensity", "ui.theme.effects", "ui.theme.blur", "ui.theme.radius", "ui.theme.rim", "ui.theme.shadow", "ui.theme.tier",
            "ui.theme.offContrast", "ui.theme.offTransparency", "ui.restart.message", "ui.restart.now", "ui.hotkey.reserved", "ui.hotkey.taken" };
        foreach (var code in OpsisStrings.SupportedLanguages)
            foreach (var k in keys)
                Assert.True(OpsisStrings.Keys(code).TryGetValue(k, out var v) && v.Length > 0, $"{code}:{k}");
    }
}
