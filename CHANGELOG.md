# Changelog

## 0.7.0 candidate — unreleased (R4 SYNC01, non-visual)
- Composition lifecycle: after GPU device loss or renderer disposal every bound form is told to restore its opaque foreground (previously only the form that noticed did); recovery re-attaches the other bindings. No visual change, no public API change.
- CI: two-clean-build byte checks for Opsis.UI.dll and the native renderer (`/Brepro`); GearWin 7.5 source added to the WPF consumer matrix.

## 0.6.1 (candidate, not released)

Refresh-safe shared combo box.

CI also builds pinned public commits of the Opsis host, News Crawler and Chronikologio against this one DLL and loads both plugins in the host.

Removed three compiler warnings (an unused field and two nullability mismatches on `Text`), moved CI to Node 24 action versions and newer pinned consumer commits.

## 0.6.0

First publication of the library source in this repository. Earlier development history is not included.

<!-- R5-CONTINUITY {"id":"R5-GOV-CONTINUITY-V2-DEV","baseline":"0cceebaff2cea4c74891a763a2da1be700552964","requirements":["R45-GOV-01","R45-GOV-04"],"existing":"V1 reusable check 9ea53a9ea823db4dfe0fdef574ff30402bc99c8e; validated V2 c29935ac59491fa303cf9ad36843440a22bdcaed, central run 50835892359 (30 regression cases, both jobs PASS).","delta":"Change only the existing reusable workflow pin to V2; record this exact governance delta in the existing journal.","paths":[".github/workflows/r5-continuity.yml"],"preserve":["Existing application source and branch history","All prior approved requirements, assets and local journals","Native CI, editorial, design and release gates"],"design":"Nonvisual governance-only change; no application or artwork modifications.","tests":"Central V2 30/30 PASS; exact repository invocation pending.","limitations":"Structural validation only; no branch protection or application certification."} -->

<!-- R5-CONTINUITY {"id":"R5-CINEMATIC-TEMPORAL-ADMISSION-01","baseline":"b732028b5e0eb07473d55037e32d7341ad03abcf","requirements":["OPS-03","CINEMATIC"],"existing":"R134 temporal_verify and analytic motion period; R159 production source snapshot and staged_recipe publication; production batch previously only used basic technical_report.","delta":"Require analytic motion-only duration preflight and existing full-decode screening for production-manifest renders before publication; attach measured evidence to staged JSON.","paths":["tools/cinematic-engine/batch.py","tools/cinematic-engine/production_temporal.py","tools/cinematic-engine/test_production_temporal.py"],"preserve":["Existing renderer and temporal verifier","Historical recipes and review renders; approved media, queue, installer and source manifest","Candidate 0.7.0 producer, native CI and release gates"],"design":"Nonvisual production admission; no artwork or visual changes.","tests":"4/4 focused local orchestration unittest cases with mocked temporal verifier; exact helper/test blobs matched at creation; native FFmpeg, full batch and hosted CI not executed for this change.","limitations":"Screening only, not proof of artistic quality, rights, physical GPU, production acceptance or unique motion beyond the verifier's documented limits. Candidate branch independently contains newer source-snapshot fixes; no merge or promotion."} -->
