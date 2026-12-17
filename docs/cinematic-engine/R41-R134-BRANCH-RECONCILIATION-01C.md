# R134 / active Cinematic branch reconciliation — 2026-12-17

Parents: a8fe55d2835690a2c21997a67aa80c900b0f4083, 73c7a859871ba30206e299203a71f291ab3aa3b4. Common base: 841bd9ac6ba26fd40cd3568a45066c66815f6a91.

Complete three-tree comparison: 362 matching changed paths, zero R134-only paths, 26 divergent paths. Compared source text for all divergent paths (including previous source review). Current implementation retained; do not revert newer renderer, resource and admission changes to older R134 implementations.

- R134 unique commit history comprises seven commits: initial tools, full-cycle motion fix and tests, quick-suite workflow/dependencies, and ledger updates. Current PlateScene retains second_half_scale; current PROGRESS contains every R134 top-level entry with identical values (55/75 historical metric). Current workflow retains R134 verification and full discovery with additional wgpu dependency, updated shell and integration branch.
- Current glTF motion/PBR split container, graph, texture, topology, skinning, quantization and animation admission into existing modules; retain expanded support and bounds. Current hydro/waves/bore2d retains wake/foam and extends shoreline; Mantaflow has shared liquid-flow contract; current reactive fire and PBR preserve later simulation/material work.
- Retain current Vulkan composite/raster/resource plan/reuse/cache, explicit renderer dispatch, bounded media probe/encode, NCNN/AI contracts, staged batch publication and production snapshots. No old implementation replay.
- This is source/history consolidation based on tree, line and targeted semantic comparison, not exhaustive behavioral equivalence or independent review of every newer source change. No new milestone credit, new scene, native render, test execution or installer approval. Other UI producer branches remain separate until compatible integration. Production rights/model/asset and actual rendering gates remain open.

All 26 divergent files retain the newer first-parent version; no executable source changes in this merge. Preserve both parent histories.
