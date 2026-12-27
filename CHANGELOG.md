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

## R5 — Reconcile exclusive notification routing into both UI toolkits

One shared router source, with WinForms and WPF namespace compatibility. Original exact distribution is unchanged and does not contain this API. New source candidate requires new binary identities and serial acceptance.

<!-- R5-CONTINUITY {"id":"R5-UI070-SHARED-NOTIFICATION-RECONCILE-20261227","baseline":"c5968a1b7942c087a4270c72eca8f852528e7a06","requirements":["CORE-04","CORE-05"],"existing":"Source 63d2ef0 introduced a WinForms notification router on a different history. Exact candidate 78baa56/c5968a1 predates the API; Kombos fb74fb7 fails CS0234 against it (run 52056663573).","delta":"Use one toolkit-independent router source linked into both assemblies with the established public namespaces. Retain the original WinForms adapter and tests, add WPF STA smoke coverage. No fallback or second presentation mechanism.","paths":["src/Opsis.UI.Wpf/Opsis.UI.Wpf.csproj","src/Opsis.UI/Opsis.UI.csproj","tests/Opsis.UI.Wpf.Smoke/Program.cs","src/Shared/NotificationRouter.cs","src/Opsis.UI/Notifications.cs","tests/Opsis.UI.Tests/NotificationTests.cs"],"preserve":["Frozen ABI 0.1.0.0 and 0.6.1.0, product version 0.7.0","Original delivery and evidence as historical, no replacement of certified files","Host-owned preferences, persistent deduplication and tray icon"],"tests":"Existing eight WinForms regression cases restored plus WPF shared admission smoke, not executed.","limitations":"New binaries require independent certification; no production pin or stable package promotion. Native display and all consumers still need acceptance."} -->

## R5 — Notification test access

Expose internal implementation only to the existing test assembly. Do not remove Unicode boundary assertions.

<!-- R5-CONTINUITY {"id":"R5-UI070-NOTIFICATION-TEST-ACCESS-20261227","baseline":"eb961457bda26440828dfc0196c4b2325cefb0cb","requirements":["CORE-04","CORE-05"],"existing":"Run 52057191711 failed CS0117 in NotificationTests at all three WindowsBalloon.BoundText assertions. The method is internal and the test assembly is not a friend.","delta":"Declare the existing Opsis.UI.Tests assembly as a friend; retain the internal helper and all original tests.","paths":["src/Opsis.UI/Opsis.UI.csproj"],"tests":"No new PASS claimed; exact Windows rerun required.","preserve":["No new public notification API","Frozen ABI and product version","All original assertions and selected-channel policy"],"limitations":"No new DLL or promotion until serial acceptance."} -->

## 0.7.0 — owner-authorized stable core distribution

Exact tested WinForms and WPF binaries with canonical design assets. Publication only from the immutable verified artifact; optional Composition retains separate evidence. See distribution/0.7.0/README.md.

<!-- R5-CONTINUITY {"id":"R5-UI070-OWNER-STABLE-CORE-DISTRIBUTION-20261227","baseline":"d96d01df75d681255cb981ecb022971816c794ea","requirements":["UI-PRODUCER","CORE-04","CORE-05","CORE-06"],"existing":"Run 52057591603 provider and eight Windows app integration paths PASS; Media CSS and 16 Node tests PASS, renderer blocked by runtime version check. Owner explicitly requests final 0.7.0 instead of candidate.","delta":"Package the exact verified binaries from artifact 17954818340, include canonical design exports and separate optional Composition archive with original provenance. Publish stable v0.7.0 only after checksums, receipts and asset verification. No source rebuild.","paths":["distribution/0.7.0/README.md","tools/package-stable-ui070.py",".github/workflows/publish-ui070-stable.yml","README.md"],"preserve":["Exact certified bytes, frozen ABI and prior release artifacts","All test and consumer production pins","Electron renderer failure and physical acceptance limitations","No new Windows queue"],"tests":"Actual provider 284/284, WPF 8 markers and 45 captures; artifact and SHA256 verified locally before staging. Publication pipeline must pass independently.","limitations":"Stable core library scope only; not all apps released or physical GPU/cinematic/installer acceptance. No claim of global CI PASS."} -->
