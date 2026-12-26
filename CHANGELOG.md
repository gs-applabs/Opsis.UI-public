# Changelog

## 0.7.0 candidate — unreleased (R5)
- R5 CORE-01: `CommandRegistry` — stable command IDs with one owner, accent-insensitive search, in-window shortcuts that refuse Windows/Office chords.
- R5 CORE-02: `LocalEventHub` — typed in-process events with consent, de-duplication and replay.
- R5 CORE-04: `DensityPreference` / `ScopeDensity` (density and text scale) and `LayoutProfile` (saved split and docked panels).
- R5 LIB-PRINT-01: shared print contract (queue discovery, settings, page ranges). It does not print.
- R5 R45-UI-04: `AccessibilityInspector` (WinForms, with theme contrast) and `AutomationInspector` (WPF).
- R5 CORE-05: measured baseline in `docs/perf-baseline.json`. CORE-06: `tools/sbom.py` (SBOM, provenance, tamper check; unsigned).
- Settings page: the Signature material card is translated into all 14 languages (it was English only).
- Settings store: a file another program is holding is no longer moved aside as damaged, and a file with a duplicated property no longer throws.
- Accessibility: slider, combo box, list, tabs, pill navigation, progress bar, scroll bar and settings search box tell screen readers their role, value, items or name.
- Controls over a transparent parent no longer paint a black box behind themselves.
- Cinematic engine: the Windows QA launcher keeps quoted arguments under PowerShell 5.1, and the Vulkan plan requests the four bind groups its material shader declares.

## 0.7.0 candidate — unreleased (R4 SYNC01, non-visual)
- Composition lifecycle: after GPU device loss or renderer disposal every bound form is told to restore its opaque foreground (previously only the form that noticed did); recovery re-attaches the other bindings. No visual change, no public API change.
- CI: two-clean-build byte checks for Opsis.UI.dll and the native renderer (`/Brepro`); GearWin 7.5 source added to the WPF consumer matrix.

## 0.6.1 (candidate, not released)

Refresh-safe shared combo box.

CI also builds pinned public commits of the Opsis host, News Crawler and Chronikologio against this one DLL and loads both plugins in the host.

Removed three compiler warnings (an unused field and two nullability mismatches on `Text`), moved CI to Node 24 action versions and newer pinned consumer commits.

## 0.6.0

First publication of the library source in this repository. Earlier development history is not included.

## R5 candidate source closure — 2026-12-26

Motion, settings, WPF density and Composition lifecycle fixes are staged on `fix/motion-reentrant-frame-r5`. No certification or release claim. See exact cumulative source delta through `1a40b75`.

<!-- R5-CONTINUITY {"id":"R5-UI-MOTION-SETTINGS-DENSITY-COMPOSITION-20261226","baseline":"c5968a1b7942c087a4270c72eca8f852528e7a06","requirements":["CORE-04","CORE-05","R45-UI-04"],"existing":"Candidate UI 0.7.0 c5968a1; exact development delta through 1a40b75. Existing motion hub, settings layout, WPF density and native Composition lifecycle retained. Canonical cinematic lane diverged and must be reconciled, not overwritten.","delta":"Reentrant animation handling, registration cleanup, search metadata preservation, WPF live control height and validation, Composition cache invalidation, HWND validation and callback lifecycle recovery.","paths":["src/Opsis.UI.Composition/CompositionGlassRenderer.cs","src/Opsis.UI.Composition/CompositionPaneBinding.cs","src/Opsis.UI.Wpf/DensityAndInspection.cs","src/Opsis.UI.Wpf/Themes/Controls.xaml","src/Opsis.UI/Motion.cs","src/Opsis.UI/SettingsLayout.cs","tests/Opsis.UI.Composition.Smoke/Program.cs","tests/Opsis.UI.Tests/Shared043Tests.cs","tests/Opsis.UI.Tests/Ui6Tests.cs","tests/Opsis.UI.Wpf.Smoke/Program.cs","CHANGELOG.md"],"preserve":["Existing public ABI and production pins","Single shared WinForms animation hub and existing native renderer","Existing reduced motion/high contrast and fallback policies","No release or binary promotion"],"design":"Existing WPF Controls.xaml opt-in styles; six standard-height setters now use the existing density resource. No new artwork; native visual and DPI review pending.","tests":"Regression tests and WPF/Composition smoke scenarios authored and read back; not executed. No new Windows certification requested.","limitations":"Candidate-only source branch; canonical lane reconciliation, compile, native tests, physical visual review, consumer integration, installer acceptance and Smooth comparison remain pending."} -->

### R5 shared spring feedback

Opt-in spring motion extends the existing animation hub; FlatButton uses it for hover feedback. Existing cubic transitions remain available. No imported Smooth code.

<!-- R5-CONTINUITY {"id":"R5-UI-MOTION-SPRING-FEEDBACK-20261226","baseline":"226afa838ca713b2a6f050f6acedeb2f550f8fa9","requirements":["CORE-04","CORE-05"],"existing":"Existing OpsisMotion/Tween single per-thread hub and FlatButton fast hover token. Smooth motion Cargo.toml declares MIT OR Apache-2.0; reviewed public crates/motion/src/lib.rs blob ca0dc88318dd7c089eb30083e5a66fd432f265fa as comparative reference, no third-party source or dependency imported.","delta":"Add opt-in critically damped spring with analytical frame integration, retarget momentum, reduced motion and finite-input guard. Adopt in FlatButton hover with bounded visual blend. Add four focused tests.","paths":["src/Opsis.UI/Motion.cs","src/Opsis.UI/FlatButton.cs","tests/Opsis.UI.Tests/Ui6Tests.cs","CHANGELOG.md"],"preserve":["Existing To/Snap/Loop API and shared hub","Existing FlatButton layout, palette, focus and accessibility","No new renderer, timer or dependency","No binary or release promotion"],"design":"Source comparison with https://github.com/fursonek/smooth/tree/main/crates/motion and existing FlatButton design. No copied source; independent C# implementation of standard damped-oscillator equation. Native animation quality review pending.","tests":"Four regression scenarios authored; Windows execution pending.","limitations":"Native WPF/WinForms visual review, API compatibility, physical GPU and consumer acceptance, reconciled branch and comparative VM benchmark pending."} -->

### R5 Composition disposal during recovery

Prevent host and renderer resurrection from synchronous lifecycle callbacks. Backdrop submit now shares the existing reentrancy guard. No new native renderer.

<!-- R5-CONTINUITY {"id":"R5-UI-COMPOSITION-DISPOSAL-RECOVERY-20261226","baseline":"f6134f184b05c48f62777d69fcb820d1cac12099","requirements":["CORE-04","CORE-05"],"existing":"Existing CompositionPaneBinding and renderer recovery, callback fanout and smoke tests; prior exact candidate delta f6134f1.","delta":"Prevent native pane resurrection if a callback disposes host or renderer during recovery, guard backdrop submit and verify live host policy after callbacks. Add two native lifecycle scenarios.","paths":["src/Opsis.UI.Composition/CompositionGlassRenderer.cs","src/Opsis.UI.Composition/CompositionPaneBinding.cs","tests/Opsis.UI.Composition.Smoke/Program.cs","CHANGELOG.md"],"preserve":["Existing native D3D/D2D/DComposition backend and public API","No desktop capture; only host-authorized backdrop pixels","No polling, existing fallback and reduced effects","No release or binary promotion"],"design":"Nonvisual lifecycle fix preserving the existing material implementation; physical review pending.","tests":"Two additional Windows smoke scenarios authored; not executed.","limitations":"Native device recovery, GPU performance, consumer packaging and single-session certification pending."} -->

### R5 external QA methods — settings and motion

Comparative test audit: [Smooth parser damage tests](https://github.com/fursonek/smooth/blob/main/crates/core/tests/garbage.rs), [Smooth CI](https://github.com/fursonek/smooth/blob/main/.github/workflows/ci.yml), [Sucrose CodeQL](https://github.com/Taiizor/Sucrose/blob/develop/.github/workflows/codeql-analysis.yml). Independently authored bounded mutation, concurrent staging and motion-invariant tests in existing xUnit projects. No external test code imported.

<!-- R5-CONTINUITY {"id":"R5-UI-EXTERNAL-QA-SETTINGS-MOTION-20261226","baseline":"40a1c525d3a7e8dcdb66ad677ecb31854b6a2e54","requirements":["CORE-04","CORE-05","CORE-06"],"existing":"Smooth source crates/core/tests/garbage.rs blob efd637b7a868fe996e4983f1b2bfe636c0ccb524, motion tests blob ca0dc88318dd7c089eb30083e5a66fd432f265fa and CI blob 3db7c675e42d1b2b16e4cde5540a669b542c4cd2 reviewed. Sucrose develop CodeQL blob 4167d3a39b45d8e6304174431dac39bdb7577ed3 and bundled experimental WinUIEx WindowManagerTests and MonitorInfoTests reviewed; those are not Sucrose native acceptance. Lively connector response incomplete; further audit pending. Existing SettingsStore recovery, MotionSpringTests and exact candidate baseline retained.","delta":"Unique writer-owned atomic staging paths, deterministic corrupted settings corpus (320 cases), concurrent write and staging preservation regression, three spring monotonicity/mode switching cases. Replace old fixed-temp obstruction fixture with actual Windows sharing denial.","paths":["src/Opsis.UI/SettingsStore.cs","tests/Opsis.UI.Tests/SettingsStoreRecoveryTests.cs","tests/Opsis.UI.Tests/Ui6Tests.cs","CHANGELOG.md"],"preserve":["Existing schema migration and backup/quarantine behavior","Existing cubic/loop and spring paths","No third-party source copied; no test duplication or additional dependency","No release or binary promotion"],"design":"Nonvisual QA and file-safety change; existing visuals preserved.","tests":"Six additional xUnit cases authored, including deterministic 320-input corpus; existing failed migration test adapted. Not executed.","limitations":"Concurrent writes do not implement optimistic merging or cross-process transaction locking; possible last-writer-wins and migration/quarantine races remain. Windows execution, upstream broader QA review, native window/DPI checks, CodeQL assessment and final single-session certification pending."} -->
