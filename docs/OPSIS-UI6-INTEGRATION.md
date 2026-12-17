# Opsis.UI 0.7.0 — cross-application integration contract

Version 0.7.0 is the unified development candidate. The `ui6` paths and selectors are stable compatibility identifiers. It does not replace the existing .NET assembly identity:
- Package/version: `0.7.0` (WinForms, WPF, Composition, CSS and design resources)
- FileVersion: `0.7.0.0` (managed and native DLLs)
- **WinForms/Composition AssemblyVersion stays `0.1.0.0`; WPF stays `0.6.1.0`** so the host and existing WinForms plugins can continue loading a single shared assembly.
- Plugin Contract DLL `OpsisNewsCrawler.Plugin.Abstractions` is **separate** and must not be changed as part of this rollout.

## Canonical themes and adapters

`src/Opsis.UI/OpsisThemes.cs` and `OpsisTheme.cs` are the canonical palette definitions, *not* the generated files.
Run `python tools/export-ui6-tokens.py` to regenerate the platform adapters. CI runs `python tools/export-ui6-tokens.py --check` to prevent drift and validate the canonical product version in `Directory.Build.props`. The design manifest records exact SHA-256 for nine generated adapters. Historical packages and consumer hash pins remain unchanged until the new binaries pass their gates.

- `design/opsis-ui6-tokens.json`: neutral theme tokens, spacing, radius.
- `design/opsis-ui6.css`: prefixed CSS variables and **opt-in** component classes for Electron/Media Suite. It never overrides Media Suite's existing `--bg`, `--accent`, native selectors or themes.
- `design/wpf/opsis-ui6-<theme>.xaml`: keyed WPF `ResourceDictionary` for WPF applications such as GearWin. No implicit styles and no changes to their existing dynamic theme brushes.
- WinForms: use `OpsisMetricCard` (bounded telemetry, accessible), `OpsisNoticeBanner` (actions/dismiss), `OpsisMediaTile` (cover art, keyboard), `OpsisTimelineCard` (history/news incident timeline), and existing `SettingsCard` etc.
- Settings in **all .NET apps**, including WPF: optional `SettingsEditSession<T>` for bounded Undo/Redo, staged Apply/Cancel, and safe rollback on persistence failure.

## Adoption matrix (no forced migration)

| App | UI stack | Safe path |
| --- | --- | --- |
| Opsis host | WinForms, WPF containers | Update bundled DLL **together with** plugins, preserve assembly identity; stage new controls on isolated pages |
| Opsis News Crawler | WinForms/WebView2 | Move dashboard/cards/live chrome to shared controls; WebView2/stream logic remains in Crawler |
| Chronikologio / san-shmera | WinForms plugin | Use `OpsisMediaTile` for artwork/calendar tiles only after matching host and plugin DLL copies |
| Opsis Media Suite | Electron/CSS | Opt-in stylesheet and `data-opsis-ui-theme` after CSS visual QA; no .NET DLL |
| GearWin | WPF | Merge **one** named ResourceDictionary then opt in to keyed styles, without replacing existing brushes |
| Opsis Appearance | WinForms plugin | Same host DLL and existing live theme bridge; new styles optional |

**Do not copy a newly built Opsis.UI DLL to only one plugin** and leave the Opsis host with an older binary. The AssemblyVersion is frozen but new methods/types still require the new implementation; update the host first, then dependent plugins together.

## Compatibility and QA gates

1. `dotnet test -c Release` on Windows with .NET 11, including the new UI6 tests.
2. Exporter `--check` and manual XML/CSS validation.
3. Gallery screenshots for dark/light/Midnight/Forest/Dawn/Contrast, 100/150/200% DPI, keyboard focus, RTL and High Contrast.
4. Test plugin host plus Crawler and Chronikologio side-by-side; check `AssemblyVersion` and deployed SHA256 for each copy.
5. Test Electron Media Suite CSS import and WPF dictionaries independently; do not opt in globally until visual checks pass.
6. Roll back consumers individually if a new **optional** UI6 control fails; old UI paths remain intact.

## Safe usage examples

```csharp
var card = new OpsisMetricCard { Heading = "RSS feeds", ValueText = "18", Detail = "healthy sources" };
card.SetSamples(new double[] { 11, 13, 16, 18 });

var edit = new SettingsEditSession<MySettings>(settings, x => x.DeepCopy(),
    (a, b) => a.SemanticallyEquals(b));
edit.Update(x => x.RefreshSeconds = 60);
edit.Apply(persist: snapshot => SaveSettings(snapshot)); // throws => unchanged draft
```

```css
/* In Electron, first import the shared stylesheet; existing theme remains active. */
@import url("./opsis-ui6.css");
/* Opt in only a particular panel: class="opsis-ui6-card" */
```

```xml
<!-- In a WPF ResourceDictionary.MergedDictionaries after existing app styles: -->
<ResourceDictionary Source="Themes/opsis-ui6-midnight.xaml"/>
<!-- Opt in only the chosen border: Style="{StaticResource OpsisCardStyle}" -->
```
