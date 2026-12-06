# R125 — original adaptive detail and temporal tile cache

Independent OPSIS implementation, no fork, no copied AMD shader, no network/API/key.
Conceptual references: AMD FidelityFX CAS (https://gpuopen.com/manuals/fidelityfx_sdk/techniques/contrast-adaptive-sharpening/), Blender adaptive sampling (https://docs.blender.org/manual/en/4.5/render/cycles/render_settings/sampling.html). Only adaptive detail and exact temporal tile reuse implemented here; not CAS/FSR conformance, motion reprojection, path-tracing sampling or GPU acceleration.

Opt-in: python render_parallel.py --scene <existing-scene> --output <new-file.webm> --detail-strength 0.45
Default strength 0 leaves the original rendering path unchanged. The cache compares each tile plus one-pixel halo byte-for-byte; never reuses approximate matches. Common rounded integer luminance delta avoids independent channel rounding. Flat areas and high local contrast are protected by adaptive gain and local bounds. Previous source and filtered frames are copied. Per worker cache: 2 * width * height * 3 bytes; does not include temporary allocations, encoder or renderer.

Local regression: 9/9 passed; exact Git blobs adaptive_detail.py c12d32c4f1052babb290909f4d94d2153976ad10 and test_r125_detail.py 566db3fe6695bb279732f0a8cdf9f4dcf41ffdf1 confirmed. Initial channel-delta test exposed independent rounding differences and was corrected before final test. Six synthetic frames alternating small localized changes, OpenCV two threads:
- FHD: uncached 1.1685s, cached 0.2935s, 3.98x; 38/40 tiles reused on final frame; 12,441,600 cache bytes.
- UHD: uncached 4.1100s, cached 0.9929s, 4.14x; 133/135 tiles reused on final frame; 49,766,400 cache bytes.
- Exact pixel equality with uncached adaptive detail on all six frames, both resolutions. Fully changing FHD test: no reused tiles, 1.1412s uncached and 1.0889s cached in one run; no general speedup claim.
- Benchmark is the filter stage only, not rendering or encoding; synthetic inputs and single timing runs, no physical AMD/production quality claim.

Integration commit d6db9058bac3c2dfa6f7a9e8fe4e2d708f2b2119. New Windows/Ubuntu GitVM workflow at dde0c32087b60be9f6a382d9a0d83cf93121506f, run 47509227456. Integration and native end-to-end video certification pending. No installer or approved media change.

Next original engineering priorities: persistent Vulkan resource lifetime and upload accounting, quality-gated temporal reprojection with disocclusion rejection, adaptive sampling with variance metrics, denoising with edge guidance, distance-based LOD, and streaming encoding profiling. No new milestone closure yet. Existing 55/75 roadmap unchanged.
