# Unified Opsis.UI candidate acceptance

The public repository is the intended canonical producer. This candidate keeps WinForms ABI 0.1.0.0 (file 0.7.0.0), Composition ABI 0.1.0.0 (file 0.7.0.0), and independent WPF 0.6.1 ABI 0.6.1.0. No production consumer pins, releases, or private repository state changed.

Every candidate push exercises the existing WinForms/live host gate, native Composition smoke and independent WPF/consumer workflow on the same SHA. Existing CI is not cancelled. WPF publication remains restricted to its own release candidate branch. Existing pinned consumer jobs are read-only; no GearWin or Chronikologio source changes.

Prior exact evidence: WinForms 0.7.0 run 48502087703; WPF frozen run 48530352569; native lifecycle run 48496061206 and fallback run 48498097388. New candidate must pass all three workflows. Physical multi-monitor GPU, accessibility, private history reconciliation, production consumer pins, and release approval remain open. No parallel renderer added.
