namespace Opsis.UI;

/// <summary>
/// The shared "Theme" page (plan 0B.4, laid out like GearWin's separate theme tab): one card for the choice (Solid / Glass dropdown + base theme),
/// ONE SEPARATE card for the colours (tint, accent, intensity) with its own Reset, and a collapsed "Advanced" group (blur, radius, rim light, shadow, tier).
/// Every change is applied live through <see cref="GlassManager"/> (no restart) and raised as <see cref="SettingsChanged"/> so the host saves it.
/// </summary>
public class GlassSettingsPage : SettingsPage
{
    private readonly GlassSettings settings;
    private readonly FlatComboBox mode = new(), baseTheme = new(), tier = new();
    private readonly FlatButton tint = new() { AutoSize = false }, accent = new() { AutoSize = false }, useThemeAccent = new() { AutoSize = false };
    private readonly FlatSlider intensity = new(), blur = new(), radius = new(), rim = new(), shadow = new(), glossy = new();
    private readonly FlatComboBox preset = new();
    private readonly SettingsRow modeRow = new();
    private readonly string[] baseKeys = { "dark", "light", "midnight", "forest", "dawn", "contrast" };
    private bool loading;

    public GlassSettingsPage(GlassSettings settings)
    {
        this.settings = settings ?? throw new ArgumentNullException(nameof(settings));
        Build();
        Load();
        OpsisStrings.LanguageChanged += OnLanguage;
        GlassManager.Changed += OnManager;
    }

    public GlassSettings Settings => settings;

    /// <summary>Raised after every change the user makes (and after a Reset); save <see cref="Settings"/> here.</summary>
    public event EventHandler? SettingsChanged;

    private void Build()
    {
        var themeCard = new SettingsCard { Title = OpsisStrings.T("ui.theme.title") };
        modeRow.Title = OpsisStrings.T("ui.theme.mode");
        modeRow.Editor = Sized(mode);
        themeCard.Add(modeRow);
        themeCard.Add(Row("ui.theme.base", Sized(baseTheme)));
        AddPageCard(themeCard);

        var colors = new SettingsCard { Title = OpsisStrings.T("ui.theme.colors"), ShowReset = true };
        colors.ResetRequested += (_, _) => { settings.ResetColors(); Load(); Commit(); };
        colors.Add(Row("ui.theme.tint", tint));
        colors.Add(Row("ui.theme.accent", Pair(accent, useThemeAccent)));
        colors.Add(Row("ui.theme.intensity", Range(intensity, 0, 100)));
        AddPageCard(colors);

        var adv = new AdvancedSection();
        adv.Add(Row("ui.theme.glossPreset", Sized(preset)));
        adv.Add(Row("ui.theme.glossy", Range(glossy, 0, 100)));
        adv.Add(Row("ui.theme.blur", Range(blur, 0, 40)));
        adv.Add(Row("ui.theme.radius", Range(radius, 0, 24)));
        adv.Add(Row("ui.theme.rim", Range(rim, 0, 100)));
        adv.Add(Row("ui.theme.shadow", Range(shadow, 0, 100)));
        adv.Add(Row("ui.theme.tier", Sized(tier)));
        var effects = new SettingsCard { Title = OpsisStrings.T("ui.theme.effects"), ShowReset = true };
        effects.ResetRequested += (_, _) => { settings.ResetEffects(); Load(); Commit(); };
        effects.Add(adv);
        AddPageCard(effects);

        mode.SelectedIndexChanged += (_, _) => { if (!loading) { settings.Mode = mode.SelectedIndex == 1 ? "Glass" : "Solid"; Commit(); } };
        baseTheme.SelectedIndexChanged += (_, _) => { if (!loading && baseTheme.SelectedIndex >= 0) { settings.BaseTheme = baseKeys[baseTheme.SelectedIndex]; Commit(); } };
        tier.SelectedIndexChanged += (_, _) => { if (!loading) { settings.Tier = new[] { "Auto", "Low", "Medium", "High" }[Math.Max(0, tier.SelectedIndex)]; Commit(); } };
        tint.Click += (_, _) => PickColor(settings.TintColor, c => settings.TintColor = GlassSettings.ToHex(c));
        accent.Click += (_, _) => PickColor(settings.AccentColor ?? GlassSettings.ToHex(OpsisTheme.Current.Accent), c => settings.AccentColor = GlassSettings.ToHex(c));
        useThemeAccent.Click += (_, _) => { settings.AccentColor = null; Load(); Commit(); };
        Hook(intensity, v => settings.Intensity = v);
        Hook(blur, v => settings.Blur = v);
        Hook(glossy, v => settings.Glossy = v);
        preset.SelectedIndexChanged += (_, _) => { if (!loading && preset.SelectedIndex >= 0) { settings.ApplyGlossPreset((GlossPreset)preset.SelectedIndex); Load(); Commit(); } };
        Hook(radius, v => settings.CornerRadius = v);
        Hook(rim, v => settings.RimLight = v);
        Hook(shadow, v => settings.Shadow = v);
    }

    private void AddPageCard(SettingsCard c) => AddCard(c);

    private SettingsRow Row(string key, Control editor) => new() { Title = OpsisStrings.T(key), Editor = editor };

    private Control Sized(FlatComboBox c) { c.Width = (int)Math.Round(220 * DeviceDpi / 96f); c.Height = (int)Math.Round(34 * DeviceDpi / 96f); return c; }

    private Control Range(FlatSlider s, int min, int max)
    {
        s.SetRange(min, max);
        s.Width = (int)Math.Round(220 * DeviceDpi / 96f);
        s.Height = (int)Math.Round(32 * DeviceDpi / 96f);
        return s;
    }

    private Control Pair(FlatButton a, FlatButton b)
    {
        var p = new Panel { Height = (int)Math.Round(34 * DeviceDpi / 96f), Width = (int)Math.Round(440 * DeviceDpi / 96f) };
        a.SetBounds(0, 0, (int)Math.Round(130 * DeviceDpi / 96f), p.Height);
        b.SetBounds(a.Right + 8, 0, p.Width - a.Right - 8, p.Height);
        p.Controls.Add(a); p.Controls.Add(b);
        return p;
    }

    private void Hook(FlatSlider s, Action<int> set) => s.ValueChanged += (_, _) => { if (!loading) { set(s.Value); Commit(); } };

    private void PickColor(string current, Action<Color> set)
    {
        using var dialog = new ColorDialog { FullOpen = true, Color = GlassSettings.ParseColor(current, OpsisTheme.Current.Accent) };
        if (dialog.ShowDialog(FindForm()) != DialogResult.OK) return;
        set(dialog.Color);
        Load();
        Commit();
    }

    /// <summary>Puts the (possibly changed) settings object back on the controls without raising change events.</summary>
    public void Load()
    {
        loading = true;
        try
        {
            mode.SetItems(new[] { OpsisStrings.T("ui.theme.solid"), OpsisStrings.T("ui.theme.glass") }, settings.ModeValue == GlassMode.Glass ? 1 : 0);
            var names = new[] { OpsisStrings.T("ui.theme.dark"), OpsisStrings.T("ui.theme.light"), "Midnight", "Forest", "Dawn", "Contrast" };
            baseTheme.SetItems(names, Math.Max(0, Array.IndexOf(baseKeys, settings.BaseTheme.ToLowerInvariant())));
            tier.SetItems(new[] { OpsisStrings.T("ui.auto"), OpsisStrings.T("ui.low"), OpsisStrings.T("ui.balanced"), OpsisStrings.T("ui.high") },
                Math.Max(0, Array.IndexOf(new[] { "auto", "low", "medium", "high" }, settings.Tier.ToLowerInvariant())));
            tint.Text = settings.TintColor;
            tint.BackColor = GlassSettings.ParseColor(settings.TintColor, Color.Gray);
            accent.Text = settings.AccentColor ?? OpsisStrings.T("ui.auto");
            useThemeAccent.Text = OpsisStrings.T("ui.theme.useThemeAccent");
            intensity.Value = Math.Clamp(settings.Intensity, 0, 100);
            blur.Value = Math.Clamp(settings.Blur, 0, 40);
            glossy.Value = Math.Clamp(settings.Glossy, 0, 100);
            preset.SetItems(new[] { OpsisStrings.T("ui.theme.gloss.subtle"), OpsisStrings.T("ui.theme.gloss.glass"), OpsisStrings.T("ui.theme.gloss.very") }, (int)GlossPresets.Nearest(settings.Glossy));
            radius.Value = Math.Clamp(settings.CornerRadius, 0, 24);
            rim.Value = Math.Clamp(settings.RimLight, 0, 100);
            shadow.Value = Math.Clamp(settings.Shadow, 0, 100);
            UpdateReason();
        }
        finally { loading = false; }
    }

    private void UpdateReason()
    {
        var state = GlassState.Resolve(settings);
        modeRow.Description = settings.ModeValue == GlassMode.Glass && !state.Active
            ? OpsisStrings.T(state.Reason == GlassOffReason.HighContrast ? "ui.theme.offContrast" : "ui.theme.offTransparency")
            : "";
    }

    private void Commit()
    {
        GlassManager.Apply(settings);
        UpdateReason();
        SettingsChanged?.Invoke(this, EventArgs.Empty);
    }

    private void OnManager() { if (!IsDisposed && !loading) { if (InvokeRequired) { try { BeginInvoke(new Action(UpdateReason)); } catch (InvalidOperationException) { } } else UpdateReason(); } }

    private void OnLanguage()
    {
        if (IsDisposed) return;
        if (InvokeRequired) { try { BeginInvoke(new Action(Load)); } catch (InvalidOperationException) { } }
        else Load();
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing) { OpsisStrings.LanguageChanged -= OnLanguage; GlassManager.Changed -= OnManager; }
        base.Dispose(disposing);
    }
}
