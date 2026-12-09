# Opsis.UI Cinematic Engine R10

Canonical shared authoring location: `gs-applabs/Opsis.UI/tools/cinematic-engine`.
Imported baseline: OPSIS R9 commit `f602dae1a5ae7d941817a8bf8c9ec433e764d2a7`, path `addons/opsis-100/authoring/cinematic-engine-r9`. R1-R9 history remains in that repository; the baseline is retained unchanged here, including historical reports, tests, and product-specific reference metadata. The `Install-Wallpapers-review.ps1` and product manifests are historical references, not an Opsis.UI installer. The media, native installer, and product-specific ownership remain with OPSIS. No existing approved media is re-encoded. This is a Python offline authoring tool; no new WPF runtime dependencies.

## R10
`asset_registry.py` validates pinned local test assets and their metadata/attribution, rejects missing/mutated files, unsafe paths and duplicate IDs, and provides an explicit approval/hash gate for existing WebM files. It does not grant legal approval, render new media, or modify the installer. `asset-catalog-r10.json` includes both external test fixtures; `test_r10.py` covers positive and negative cases. `mechanical-approval-r10.json` maps the existing approval to the existing queue ID. Future product integration must explicitly call the admission gate before packaging; old installer is unchanged.

Run `python -m pip install -r requirements.txt`, then `python -m unittest -v test_r10` and `python asset_registry.py` from this directory. The latter requires a full repository checkout with both fixture binaries and licenses. Existing renderer commands remain in README.md. For already approved media, call `admit_approved_media(queue, scene_id, path, approval)` from a trusted packaging script. The registry does not verify video codec/frames; existing engine.validate/quality.technical_report are separate gates.

## Prior revisions (original source history)
R1 df0d10eaf69873c8c9acf6da6603616a9fa3bab2; R2 94ca9485f85a1fe1068ac2e7217e8414659b87ad; R3 5bbe5f6f8ea74aa9fc241aae8d7b304b9e424a9c; R4 389a8df12a9a36225e429f78a0860b9fd99dcb5d; R5 2cdf890be62aa9750036114e0f1805e3de055091; R6 ce60f1b743cb66b8a125e91b834778932e94f086; R7 532aece557005b9247db268767b326c459f9f88a; R8 b2989c2b0f6289685c2141aa6ef2edf396aa22c3; R9 f602dae1a5ae7d941817a8bf8c9ec433e764d2a7.

R9 Windows smoke succeeded in OPSIS CI 46848905251; 4K full-duration job still running at migration check. Neither is native OPSIS playback certification. Previous external Fox and morph fixtures CI succeeded. Local AI hardware, physical fidelity and complete product integration remain open. No image generation or paid services used for this pass.
