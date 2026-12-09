# R106 — Local Windows compatibility evidence

2026-12-04. Source: user-provided R106 results ZIP; original archive SHA-256 `9c47d68841a28bc85ff9fe6c0866037c6efb38bd474ce3999e39734e6242a82a`. Summary, engine logs and five TRX runs inspected, not independently rerun. Raw user logs and local paths are not committed.

## Results
- 54 PASS, 0 FAIL, 3 NOT_RUN.
- .NET SDK 11.0.100; UI 0.6.0 220/220, UI 0.6.1 221/221, precompiled 0.6.0 test consumer with candidate DLL 220/220. Distinct TRX runs.
- Candidate source `5c74ce81588a4e0db99a17eeef1a8d1ec0b7416f`; DLL SHA-256 `3f6b76a154564e9d2bdeb7eeb25af9eca2b506fe3f2f6987144af456084b2f83`. Baseline `a55e59053e18c5f633bbb7f7ca1602f83a412f17`.
- Host `c840b8b405f6f603565b26645cd3b3750ce03071` builds with candidate DLL: 0 errors, 7 warnings. NewsCrawler `75a427ffea14a9dc15b7a9ebb1f27ad25c176aa6` 112/112; Chronikologio `1a2ef201e7fc2748e56379aa62973f3743c3bf96` 81/81. No live host/plugin smoke or final distribution hash verified.
- Engine `a724655accf1bc2867076ac6f25f83ea018320c2`: Python 3.15.2, pip check PASS, 637/637 unit tests, 3 dependency smoke tests, 9 WGPU API/contract tests, 68 AI structural tests, 8 quick checks. Focused test runs overlap discovery suite. NumPy 2.5.5, SciPy 1.18.1, Pillow 13.0.0, OpenCV 5.1.0.95, trimesh 5.2.2; WGPU 0.33.0 API gate passes. Native WGPU rendering not run.
- FHD synthetic 1920x1080 VP9 60 decoded frames, 1 s, generation elapsed 10.14 s; no production media approved. Actual AI dependencies/inference not installed/tested in this run.

## Decision
Accept local scoped library/compiled-consumer and CPU compatibility evidence. Do not merge unrelated branches, replace existing distributed DLLs, declare universal compatibility, or promote WGPU hardware/AI candidates. Installer, physical GPU and real AI inference remain open. No change to 55/75 Cinematic Engine milestone count because the CPU milestones were already counted. Private CI failures are not retroactively converted to passes. Full records appended to PROGRESS.json.
