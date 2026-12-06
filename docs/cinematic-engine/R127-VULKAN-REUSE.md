# R127 — scoped Vulkan device and frame-local material reuse

Base R126 b43cef6f9457d557d432e1de17a1b0808c8959d8. Original implementation inspired by resource reuse guidance, no fork or copied renderer:
- https://gpuopen.com/learn/rdna-performance-guide/
- https://gpuopen.com/learn/vulkan-device-memory/
- https://docs.vulkan.org/samples/latest/samples/performance/descriptor_management/README.html

Opt-in recipe keys: renderer_backend: vulkan-software or vulkan-hardware, renderer_persistent_device: true, renderer_reuse_materials: true. Both reuse flags default false. batch.py opens PlateScene.render_session; direct users must use that context explicitly if persistent mode is requested. One device is retained for the session, no adapter fallback, same thread only, closes on errors. Material texture views and samplers deduplicated within each render call by format, mip dimensions, SHA256 and exact content comparison. Sampler key includes addressing, filtering and mip count. Per-frame resources destroyed after each call. Cross-frame persistent texture/buffer/pipeline caches are NOT implemented. Conservative resource limits remain unchanged and continue to count duplicate payloads. GPU residency and physical VRAM are not measured. No approved wallpaper or UI changes.

Local CPU tests: 12/12 passed, mock device and resource factory, no native GPU. Exact Git blobs confirmed: vulkan_reuse.py 3dd5c49fe2128935eb6bf2e0904b0fde9a4055e6, test_r127_reuse.py 385c00e9e4a8dcc8ff8da102b795470672a4f2df.
Synthetic accounting: 24 objects, eight texture slots each, one shared 1024x1024 RGBA image and default 1x1 textures. 192 texture requests, four creations; 192 sampler requests, one creation. Logical requested bytes 100663968, uploaded bytes 4194316, avoided 96469652. Mock factories, not actual transfer telemetry or timing. Five simulated device acquisitions request exactly one device.
Native parity test authored for three frames, changed texture and exact color/depth comparison; not executed locally (wgpu absent).
R126 CI run 47510033062 failed Windows and Ubuntu, steps absent, logs 404 BlobNotFound. R127 CI 47540027925 failed both contract jobs and software Vulkan, steps absent. Native certification pending. Batch integration source only, not locally executed; encoder can publish review output before final session cleanup, so failure at final cleanup may leave unapproved media without a report. No new milestone closure; 55/75.
Next: native parity evidence, persistent immutable GPU buffers and textures across frames within measured budgets, pipeline reuse, adaptive sampling/resolution with objective quality gates, real full-duration benchmark.
