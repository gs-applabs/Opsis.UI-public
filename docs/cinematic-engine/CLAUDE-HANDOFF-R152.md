# Cinematic — R152 source-first handoff (2026-12-16)

**Owner decision:** finish all remaining implementation before starting the consolidated Claude validation phase. This file is a staged handoff, NOT a declaration of source closure. No tests, builds, GPU renders or new CI dispatches were performed during R149–R152; commits request skip ci. Historical test results remain evidence of their exact earlier revisions only. No release, no promotion or merge, no changes to historical certification.

## Exact source

- Candidate: `chatgpt/cinematic-code-first-r135`, source head `9440172f69fac89f93a840ef3e48f83b60d34c3c`.
- Prior R148 ledger: `88cfb500b21838ba5b4642f7a1a66d8760f91d76`.
- Parallel Claude branch observed `feat/cinematic-claude-r134` at `73c7a859871ba30206e299203a71f291ab3aa3b4`; main at `ec1377dd58874c9fd7746adc90274d555b3c5e42`. Reconcile unique source changes before writing; no blind merge or duplicate solver.
- 10 engine files changed, +234/-34. R149 sidedness/UV tangent convention; R150 bounded image decode; R151 reduced periodic hydraulic wheel drive; R152 eleven independent transformed texture UV pairs in Vulkan spatial clearcoat. R152 retains the prior eight-pair helper contract for diagnostics and uses extended payload in the actual spatial rendering path.
- Latest implementation commits: R149 `f88fee4584b0396d749ee8b0db233b2e5f9d7d23`; R150 `5f4188376a5ce031959c8a977079c46fe3e8657b`; R151 `49a1984b65101c9567fdd4cc8922873f8e6cf1bd`; R152 `9440172f69fac89f93a840ef3e48f83b60d34c3c`.

## Remaining work, not all tests

| CE | Source / external input still to reconcile before QA | Final acceptance (Claude) |
|---|---|---|
| CE01 | Additional genuinely required glTF extensions; full supported subset semantics, not all Khronos extensions. Review graph/accessor admission and supported material inventory. | Actual GLB integration, conformance fixtures, PNG/JPEG/WebP, skinning, mirrored winding and material variants. |
| CE03 | Real breaking-wave / 3D spray / fluid-rigid coupling where needed by production recipes. R151 is a linearized undershot wheel, not full CFD. | Native Mantaflow/Cycles bake/render, measured mass/momentum/torque and seams. |
| CE05 | Verify current reactive transport/chemistry code against specified production scenes; implement actual absent features only. | Physical and visual combustion validation. |
| CE06 | Remaining CPU/Vulkan feature parity; actual adapter/resource instrumentation and integration, including R152. | Native WGSL compile, pixel/depth comparisons, transparency and memory measurements, AMD. |
| CE07/08 | Reviewed exact NCNN model bundles are external inputs; existing R144 pipeline source, check real backend integration. | Actual RIFE/Real-ESRGAN inference, full resolution sequence, quality and temporal evidence. |
| CE09 | Reviewed actual model snapshots and native adapter compatibility (LTX, other approved models only); R145 evidence contract is source, not actual inference. | Native inference, model provenance and output/VRAM checks. |
| CE10 | Actual Standard/preview gallery asset inventory and rights inputs; reconcile existing built-in 260 assets, do not fabricate external asset lists. | Originality and rights review. |
| CE11 | Production scene recipes and assets (water, foliage, weather, fire, etc.) and actual asset preparation. | 30–60s FHD/UHD60 native production clips, seam/unique temporal content, visual approval. |
| CE13 | Audit existing installer migration/recovery source and implement genuine residual gaps. | Supported Windows installation, upgrades, rollback and recovery. |
| CE14 | Physical AMD setup and approved models; no direct access to user's machine. | Exact physical GPU rendering/inference/VRAM evidence and installer acceptance. |

All original 75 milestone identities and acceptance conditions are preserved. 55/75 implemented-or-observed remains; do not mark a lane complete because source was added.

## New source review priorities (only run QA after owner/source closure)

1. R149: default `Material.double_sided=True` preserves authored meshes; imported glTF defaults to false. Existing fixtures with back-facing winding may need valid front-facing fixtures, not weakening the new behavior. Validate CPU/Vulkan camera-facing agreement for near clipping, both windings, rigid mirrors and skinning; shadow casting is deliberately unchanged. Normal-map imported tangents used only for UV0 without transform. Limited unlit raster rejects single-sided materials rather than silently ignoring them.
2. R150: explicit MIME and header-based dimension/cache gate; fixtures without required MIME may need standards-compliant updates. Check valid RGB/RGBA PNG/JPEG/WebP, malformed/animated/oversized cases, aggregate 256 MiB decoded cache, sampler and buffer bounds; no external retrieval.
3. R151: optional `wheel_physics` on named millrace with `wheel_revolutions`. Example author input: radius_m 0.6, inertia_kg_m2 8, drag_n_per_m_s 100, bearing_n_m_s 10, load_n_m 20, ripple 0.05, ripple_cycles 2; 3 signed whole rotations in 30s. Derived flow velocity is an authored target, not a measured physical property. Check exact loop geometry/tangents, periodic speed/acceleration, positive relative flow, wheel and water phase correspondence, rejection bounds and foam ratio. Do not equate this with validated 3D torque feedback.
4. R152: check eleven distinct transformed coordinates; 3 vec4 records per vertex at existing binding 17, 96-byte uniform, 44 interstage components/16 locations by source layout. Native compile is pending; verify actual shader anchor transformations, derivative uniformity, storage indexing, mixed masks, no missing textures, GPU limits and resource accounting. Existing eight-pair diagnostic helper remains opt-in compatible.
5. Existing deferred R135–R148 integration: `test_r135_gltf.py`, `test_r137_spatial_coat.py`, `test_r140_water_scene.py`, `test_r140_water_temporal.py`, `test_r141_liquid_flow.py`, `test_r144_ncnn_chain.py`, `test_r145_inference_evidence.py`, `test_r146_skin_integration.py`, `test_r148_vulkan_integration.py`, `qa-r148-holdout.py` and full existing suites. Do not execute now. At QA handoff pin exact reviewed revision and record each actual result, fix failures, rerun affected gates. Software Vulkan does not replace physical AMD. No test suppression or fake certification.

## Source-first stop gate

Do not start final QA until every genuine implementation residual is closed or explicitly identified as an external asset/model/environment dependency. Claude receives the final exact source head after code closure, not this intermediate head. No autonomous Claude execution is initiated by this file.

## Source-first continuation R153–R155 (2026-12-16)

Latest implementation source `5e759a2f1c715a8d3fd43b0f296ceb022e51ee60` replaces the earlier staged source head for review. No tests, builds or CI dispatches initiated in this increment; skip-ci commits. 5 engine files, +249/-41 lines. Source closure remains false.

- R153 `3098760a11e93a1eb3e9329c9bfee30cfc95a40c`: bounded iterative world transforms and graph admission, typed animation accessors, channel uniqueness and finite keyframe time, checked indices. Review old fixtures constructing objects without normal initialization; use conformant fixtures, no safety regression. Check deep/cyclic graphs, invalid parent/child indices, affine matrices, sparse inputs and duplicate channels.
- R154 `9e2f050f9219f25ea8c46d9e7f71bfa70e5bf7fb`: explicit full scene or node subtree in existing shared-depth PBR PlateScene, preflight 128 primitives / 200k triangles / 600k vertices, common pose evaluation per frame. Recipe: replace single `node` with `scene:0`, or specify `node:0, subtree:true`; requires `pbr:true, shared_depth:true`. Single-node legacy path remains. Validate multi-node world and skin transforms, duplicate draw rejection, bounds and mixed materials.
- R155 `5e759a2f1c715a8d3fd43b0f296ceb022e51ee60`: KHR_mesh_quantization typed position/normal/tangent/UV and supported morph delta import; existing accessor normalization, world/skin and texture transforms provide dequantization. UV morph sampling added. Official reference https://github.com/KhronosGroup/glTF/blob/main/extensions/2.0/Khronos/KHR_mesh_quantization/README.md . Full Khronos conformance not asserted; validate byte/short normalized and raw formats, padded vertex stride, sparse accessors, morph deltas and transformed UVs; review any remaining required extension cases. No new runtime results.

Continue actual residual source in CE01/03/05/06/09/11/13 and reconcile external asset/model inputs before consolidated Claude QA. Preserve R152 and prior review instructions. Do not equate import functionality with native renderer or physical acceptance.


## Source-first continuation R156–R159 (2026-12-16)

Exact implementation head `de1fcb342e64e24f7e8616a51c919b184c09e5c1`, branch `chatgpt/cinematic-code-first-r135`. Three source commits; eight engine files, +365/-48, verified through GitHub compare. Parallel Claude branch observed at `73c7a859871ba30206e299203a71f291ab3aa3b4`: seven ahead/142 behind pre-pass; no blind merge or unique-source closure claim. No tests, builds, GPU renders or deliberate CI dispatch in this increment; no milestone credit.

- **R156/R157** `e3ca50f4cc566858eec369c0afd472bfe02070a5`: CE06 request actual exposed wgpu device limits, retain exact pinned-version deferred-limit behavior, reserve bounded session envelope; check actual device limits on each frame and do not recreate while caches are live. Claude must verify both pinned wgpu runtimes, adapters with device defaults below adapter maxima, reusable sessions with larger later frames, shader compile and resource accounting. CE09 strict integer AI settings/seed and prompt admission; stage bounded raw RGB and encode/probe/decode under a shared deadline, disk and media budgets. Validate valid native RGB sequence, failure/timeout/no-clobber, and real reviewed CUDA/ROCm inference separately.
- **R158** `e07d5d5dd2bd5667619f7aac00aaeb9da618e10e`: CE03/11 opt-in `water_spray_3d` using existing named water source and mask/ROI. Layer accepts `spatial: {"camera_distance_m":5,"impact_drop_m":0.25,"depth_spread_m":0.12,"air_drag_per_s":0.35}`. Analytic gravity/drag transport in camera-space metres, perspective derivative, common impact plane and explicit impact events, periodic emission. Validate near-plane rejection, zero drag, impact times/velocities, ROI/occlusion and seam; not a volumetric CFD, breaking-wave solver or two-way rigid-body interaction.
- **R159** `de1fcb342e64e24f7e8616a51c919b184c09e5c1`: CE10/11 production candidate admission in existing batch entry point: `python batch.py --recipe <recipe.json> --production-manifest <reviewed.json> --production-manifest-sha256 <trusted-pin> --output <directory> --width 1920 --height 1080 --fps 60 --duration 30`. Manifest keys: schema=1, sceneId, recipeSHA256, assets (exact embedded asset paths mapped to sha256/license/provenance/rightsReviewed/rightsEvidence). Uses queue exclusions, bounded source snapshot and embedded GLB restrictions; outputs unapproved candidate only. Test trusted pin mismatch, Windows path alias, source change, external URI, held/rejected scene and full staged render; actual rights and asset acquisition remain external.

Remaining genuine source and external dependencies: CE01 residual extension review; CE03 nonlinear wave/CFD and fluid-rigid coupling; CE05 combustion production coverage; CE06 full native material/shader parity and actual resource instrumentation; CE07/08/09 reviewed model bundles and native inference compatibility; CE10/11 original assets and authored production scene recipes, no new media produced; CE13 actual host installer migration and recovery source audit. No source closure, final handoff, release, or certification. 55/75 historical implemented-or-observed remains; do not infer a code-completion percentage from changed files.
