# R4.1 UGP01/02 — shared 0.7.0 and Cinematic integration
Owner scope: MotionDesk Studio is an old OPSIS name; ERP Importer is independently delegated.
Parents: Cinematic 3cfd5df34ed68fdd45b0582612f6eb4684fea0cd; UI 0.7.0 62d602ba556f0295e665feb21cadaff6a2017e5e; common ancestor 880aca1a5177ac31121df523d2146e6494fa07f7.
Full recursive tree comparison (not exhaustive runtime review): 49 Cinematic-only changed paths, 25 UI-only, 37 identical changes, 19 overlapping changes.
All UI-only blobs imported exactly, preserving 0.7.0 version, 9 design exports, WPF/WinForms, native composition packaging and FlatSlider/Motion source. Cinematic-only files retained. Overlapping cinematic source retained as the richer revision: typed animation pointers, animated materials, full admitted glTF subset, current water/actor/phenomena, Gerstner/foam, renderer resource preflight and shared shadows/HDR cache. CompositionPaneBinding lifecycle code equivalent (comment difference). Three workflow overlaps reconciled: UI 0.7.0 producer/consumer contracts, exact WinForms rebuild, native version resource plus reproducible rebuild without deleting RC, previous isolated diagnostic GearWin source row retained. No release workflow restored, no production DLL pin modified.
Overlapping paths:
- .github/workflows/ci.yml
- .github/workflows/composition-smoke.yml
- .github/workflows/wpf-public-candidate.yml
- src/Opsis.UI.Composition/CompositionPaneBinding.cs
- tools/cinematic-engine/batch.py
- tools/cinematic-engine/gltf_motion.py
- tools/cinematic-engine/gltf_pbr.py
- tools/cinematic-engine/pbr_scene.py
- tools/cinematic-engine/plate.py
- tools/cinematic-engine/reactive_fire.py
- tools/cinematic-engine/vulkan_composite.py
- tools/cinematic-engine/actor_path.py
- tools/cinematic-engine/gltf_graph.py
- tools/cinematic-engine/natural_phenomena.py
- tools/cinematic-engine/vehicle_rig.py
- tools/cinematic-engine/water_flow.py
- tools/cinematic-engine/water_obstacles.py
- tools/cinematic-engine/water_spray.py
- tools/cinematic-engine/wind_deform.py
Pending: exact build, workflow execution, actual consumer binary/manifest adoption, native shader/GPU validation, independent semantic and regression review. Older delivery/main and frozen historical refs remain separate. No test/asset generation, release or source-completion claim.
