# R4.1 — convergence of all 18 OPSIS.UI-public refs

2026-12-18. First parent 6d4dab2e029b2b4a53cfceae44b73a1c4145df0b, candidate/ui-0.7.0. All listed branch tips are preserved in ancestry, no branch deletion, retagging or release. Five refs already shared the first parent; four were strict ancestors; nine had unique history. The historical comparison against the first parent showed only CI, evidence/package paths and delivery tooling; no divergent library or Cinematic source changes.

## Reconciliation decisions
- Keep the newer 0.7.0 producer, WPF/WinForms/Composition consumer gates and Cinematic code intact; do not restore obsolete 0.6.1 CI over current CI.
- Preserve historical exact DLL/ZIP/manifest and source pins at their original versioned paths, without promoting them as current binaries. The imported tools/stage-exact-unified-delivery.py is a pinned historical reproducer, not a current release builder. Physical acceptance of the historical unified development artifact is NOT_TESTED.
- Keep old conflicting CI files byte-identical under docs/history/r41-merge-workflows, outside active workflow discovery. Old release publishing workflow is evidence only, not reactivated. The exact frozen WPF diagnostic workflow adopts the divergent no-publication revision (including its additional GearWin native UI sweep). Scope its job permission to read. The separate historical evidence staging job can only run on its original branch. Existing current CI gates unchanged.
- Add canonical 0.7.0 candidate/main to the existing Cinematic CPU verification trigger; do not create a second renderer or CI engine. The full optional quick-suite remains informational; no GPU/visual certification implied.
- The private archived Opsis.UI repo is not modified; this is the canonical public producer. Historical package bytes are not rebuilt and must not be used as evidence for the new head.
- Nine divergent tips merged with explicit tree decisions, not a blind ours merge.

## Divergent tips
- candidate/wpf-0.6.1-net11: 470bf1f0340846deaf16c02b70c9e339d24b5da5
- cert/ui061-public-net10: 9f8920184b13b90443492e09f6186b973d0c5121
- delivery/ui-0.7.0: 55271412f29883642949f5391263da029aaf33c5
- evidence/ui061-main-841bd9a: 96727521eaa6a441decd561ab895bd7f11a674d4
- evidence/wpf061-frozen-c5f73a7: 96554f2960b6b2797e54d164cde9c5f9e732dcd2
- gate/crawler-0.31.0-host: 343ed5f747815103a70a6968d88a1017115cb29e
- integration/ecosystem-current-3600: 899589ee870e2b447c73f69caf66c74d0365045d
- release/ui061-runtime-closure: 7d0270353006074fc40ceff6fa4d86cb75dcfe5d
- release/0.6.1-net11: 7b25416765c8d87bea95443eb7d9318e6c91f90c

## All reviewed refs at start
- candidate/ui-0.6.1: f4f65a03d09f7dbe7b281b54b4ca30fdb1fc1a76
- candidate/ui-0.7.0: 6d4dab2e029b2b4a53cfceae44b73a1c4145df0b
- candidate/wpf-0.6.1-net11: 470bf1f0340846deaf16c02b70c9e339d24b5da5
- cert/ui061-public-net10: 9f8920184b13b90443492e09f6186b973d0c5121
- chatgpt/cinematic-code-first-r135: 6d4dab2e029b2b4a53cfceae44b73a1c4145df0b
- chatgpt/ui070-version-parity: 6d4dab2e029b2b4a53cfceae44b73a1c4145df0b
- delivery/ui-0.7.0: 55271412f29883642949f5391263da029aaf33c5
- evidence/ui061-main-841bd9a: 96727521eaa6a441decd561ab895bd7f11a674d4
- evidence/wpf061-frozen-c5f73a7: 96554f2960b6b2797e54d164cde9c5f9e732dcd2
- feat/cinematic-claude-r134: 6d4dab2e029b2b4a53cfceae44b73a1c4145df0b
- feat/ui-nonvisual-sync01: 6d4dab2e029b2b4a53cfceae44b73a1c4145df0b
- gate/crawler-0.31.0-host: 343ed5f747815103a70a6968d88a1017115cb29e
- integration/ecosystem-current-3600: 899589ee870e2b447c73f69caf66c74d0365045d
- integration/r3-glass-composition: f281e9775a1251984ccb18b79e7b8ab95a4a6a42
- integration/r3-one-public-ui: 0d8b077a347b5f3ef2e53f4a1c97de925e229646
- main: ec1377dd58874c9fd7746adc90274d555b3c5e42
- release/ui061-runtime-closure: 7d0270353006074fc40ceff6fa4d86cb75dcfe5d
- release/0.6.1-net11: 7b25416765c8d87bea95443eb7d9318e6c91f90c

No production promotion. Exact post-merge CI and current consumer evidence still required. Historical evidence is independent of current acceptance.
