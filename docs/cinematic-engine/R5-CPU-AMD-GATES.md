# R5 — split CPU and physical AMD completion plan (2026-12-22)

Owner directed CPU/host work first, physical AMD later. Keep the 75 fixed criteria and 57 completed. This is a scope and dependency map, not new roadmap or milestone closure. Ordinary landscape footage and photo motion overlays excluded from final art. No default/release promotion.

| Open milestone | Work before AMD | Physical or other remaining acceptance |
|---|---|---|
| CE01 remaining glTF extensions/conformance | complete remaining importer and CPU/software Vulkan tests, exact Khronos fixture comparison | actual GPU parity is separate CE06; full extension/tangent conformance remains open |
| CE03 breaking waves and validation | CPU 3D fluid/overturning and quantitative validation; existing shallow-water bore is insufficient | physical fluid reference/visual evidence; no AMD prerequisite for numerical work |
| CE05 physical/visual combustion | actual CPU simulation, quantitative and visual review | reference and art acceptance; AMD not required for CPU validation |
| CE06 renderer feature parity | software Vulkan comparisons and missing code | physical feature parity must use actual target |
| CE06 VRAM/resource validation | resource admission, instrumentation and exact test fixtures | measured RX 7900 GRE VRAM, lifecycle, no software-device substitution |
| CE07 physical quality | source-built official inference works in software Vulkan but 0/4 MAE improvements for mechanical samples; evaluate suitable models and codec-matched references | actual physical AMD model performance and quality |
| CE08 physical quality | real CPU full 900-midpoint sequence temporal PASS; codec-matched quality and source-native references | physical AMD full-profile performance/quality |
| CE09 reviewed actual model snapshot | review pinned source, download, verify exact inventory and safetensors on CPU; existing bundle preflight does not create missing snapshots | actual weights and local storage/rights need verification; AMD not required for hashing |
| CE09 successful inference | prepare exact compatible runtime and input, don't replace I2V with T2V | actual GPU inference |
| CE09 hardware/output validation | prepare bounded workloads and independent output verifier | physical inference, VRAM and output |
| CE10 Standard inventory | locate actual external distributable, compare actual media bytes | missing package bytes, not AMD |
| CE10 Preview inventory | locate actual external preview distributable, compare actual bytes | missing package bytes, not AMD |
| CE10 rights/originality | source/license and exact visual inventory review | final art and rights acceptance, not AMD |
| CE11 production scene review | native FHD/UHD original Rain Glass temporal PASS, more authored scenes and live interaction | full production criteria and review, not AMD-dependent for authoring |
| CE11 final visual approval | actual visual comparison, not schematic | owner approval of complete scene, not AMD alone |
| CE13 migration/recovery | actual 3800 core upgrade matrix passed in Windows 2025, exact local package owner roundtrip workflow added | live cinematic package migration/rollback with admitted payload, separate from core setup |
| CE13 supported Windows certification | Windows VM coverage and actual host/installer tests | supported Windows desktop acceptance; no AMD required for basic installer |
| CE14 physical AI/render certification | exact hardware-specific workload and evidence preparation | actual AMD GPU |

## Existing launcher
Use the existing pinned source checkout, no new BAT and no driver install. Default remains all tests. CPU scope excludes physical workers and ROCm/WSL execution. AMD scope excludes repeating CPU-only unit/fixture rendering. The existing all-in-one launcher is still available. Run from repository root in PowerShell:
```powershell
# Optional read-only check of local model bundles, using the existing compatible Python.
python tools/cinematic-engine/qa-r133/bundle_preflight.py
# Existing launcher, explicitly select physical AMD only when the owner is present.
powershell.exe -NoProfile -File .\tools\cinematic-engine\qa-r133\Start-QA.ps1 -Scope amd
```
The latter retains existing guarded private dependency/bootstrap paths and may download models only under existing explicit runtime/disk/RAM admission checks. No automatically trusted runtime from Linux diagnostics; Windows bundle and adapter mappings still required. Scope-specific NOT_RUN is not PASS. Do not equate core installer upgrade with cinematic add-on migration.

Current CPU/VM evidence: Rain Glass FHD/UHD 1800 distinct decoded frames each (51005826901). Original RIFE full sequence CPU 1800 frames temporal PASS (51006392740). Actual official ESRGAN software device 4/4 inference but no fidelity gains in mechanical samples (51004085424). Actual core installer upgrade 51009073217. Interactive WebView2 initial test failed; explicit accessibility diagnosis rerun pending. Roundtrip actual compiled host owner workflow pending. No new milestone until exact gate closed.
