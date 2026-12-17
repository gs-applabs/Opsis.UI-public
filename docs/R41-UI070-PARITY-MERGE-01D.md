# R4.1 01D — UI 0.7.0 candidate / version-parity reconciliation

Compared complete trees at common base 1596abc36e18fc0bbe296df9abebb090013308a5. The version-parity branch has one changed path, FlatSlider.cs, overlapping candidate changes. Retained the newer candidate's hover, high contrast, lifecycle and capture handling, including the parity branch's range arithmetic, Scroll contract and input behavior. Reconciled thumb geometry for short controls, double precision coordinate mapping and local-only keyboard admission (ignore handled, unfocused, Ctrl/Alt events).

Both source branches share this two-parent merge. Delivery/ui-0.7.0 is a historical binary snapshot, not automatically regenerated or certified; no binary/hash or frozen ABI pin changed. Cinematic/Composition integration remains a separate reconciliation. No runtime tests or visual acceptance executed.
