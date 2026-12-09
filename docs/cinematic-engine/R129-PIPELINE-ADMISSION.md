# R129 — selective vertex admission and session-local shader/pipeline object reuse

Base R128: 01aa2c87501483203ab02f9db38a9622ba7bfe81. Original implementation, no fork. Conceptual reference: https://docs.vulkan.org/samples/latest/samples/performance/pipeline_cache/README.html and second-observation admission (not full 2Q). No external network service or paid API.

Recipe options (both default false): renderer_smart_admission requires positive renderer_persistent_cache_mib; renderer_reuse_pipelines requires renderer_persistent_device. VertexAdmission records at most 512 SHA-256 descriptor/shape/dtype fingerprints. A vertex payload is not admitted on its first render call; a second distinct call with identical fingerprint can admit it. Final cache lookup still requires exact bytes. History is cleared on cache reset. This does not predict movement, and render calls are not necessarily unique video frames when multiple groups are drawn. Nonvertex textures and uniforms retain R128 behavior. History can evict a still-resident fingerprint, causing a safe redundant upload. Existing 64 MiB payload cap and conservative frame plan remain unchanged.

PipelineObjects retains up to 24 immutable device-local shader modules, bind-group layouts and render pipeline objects. Explicit keys separate opaque/blend/gather and clearcoat variants. Render targets and per-frame bind groups are not retained. Python references dropped on session close before device destroy. No on-disk native VkPipelineCache binary, no measured compiler or driver memory bound. Current fixed renderer key set fits the object cap; extending the renderer requires corresponding key review.

Actual local evidence: Python 3.13.5, NumPy 2.3.5, 11/11 test_r129_policy tests passed. Exact Git blobs confirmed for vulkan_cache_policy.py 3ebb5903f64b9e9e0ecdd6f342d172292085df5c, test_r129_policy.py d53cb360d3413b3078264132e29b4a143abe8f30, vulkan_immutable_cache.py b40a74306f5f87da480b83544690deba8920e9ba, vulkan_resource_safety.py ecd0053de246fb96551dc71c3ad04f92389fa848 and benchmark_r129_policy.py 27805ae3da3dfdacec14d481e122184396981bd8.

Synthetic 60-call benchmark with 8 MiB payload cap, one static texture, one static vertex buffer and one distinct changing vertex buffer per call:
- R128 admission: resident 7650304 bytes, 4 entries, uploaded 74466304 bytes, 118 hits.
- R129 admission: resident 5346304 bytes, 2 entries, uploaded 75618304 bytes, 117 hits; 61 deferred vertex requests. Resident payload reduction 30.12%; extra 1152000 upload bytes due to warmup. No general upload speedup claim.
- Seven mock immutable objects requested each call: 420 requests, 7 creates, 413 hits. No actual GPU timing. Reproducer: python benchmark_r129_policy.py.

R128 GitVM 47555080359 failed all three jobs without recorded steps. R129 GitVM 47555729981 initially queued; final result separate. Local wgpu absent; native parity test authored, not executed. Integrated PlateScene/batch/renderer changes not locally executed. Adaptive resolution and lighting reuse not implemented in this pass. Approved media, installer, default settings unchanged. Progress remains 55/75.
