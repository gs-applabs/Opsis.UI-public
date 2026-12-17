# ULTRA GIGA PASS 06B — directional lighting and HDR resource parity

Base: e78488674ddd8e2d9e664f98b475083703de8b9c. CE06.

- CPU and Vulkan consume the same directional shadow geometry and texel bias; CPU footprint is preserved. Vulkan converts shared coordinates and bias into normalized device depth. Bounds are accumulated per mesh instead of concatenating all projected vertices. This does not claim pixel-identical raster coverage or multiple-light shadows.
- Native-compatible HDR environment mip generation for odd/NPOT images, including final one-pixel axes. Existing power-of-two sequences and CPU reflection lookup remain supported.
- Actual render path reuses immutable rgba16float HDR environment texture views through the existing optional Vulkan session cache, with byte-exact mip identity, normal frame ownership, unchanged conservative accounting and separate per-frame light uniform. Cache disabled remains the default uncached path.
- Review: projected XY pixel coordinates and normalized Z/bias agreement, planar and nonplanar shadow receivers, alpha-masked shadows, odd sizes including 3x3 and 7x13, HDR seam/filtering and animated yaw/strength with unchanged and changed texture data. Native shader compilation, physical VRAM measurement and runtime validation remain open. No tests, builds, renders or new visual assets produced. No milestone closure, promotion or certification.
