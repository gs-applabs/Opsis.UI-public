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
