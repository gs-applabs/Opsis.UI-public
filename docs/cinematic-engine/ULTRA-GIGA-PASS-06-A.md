# ULTRA GIGA PASS 06 — source increment A

Base: 1ab0778701100eb51cf7346ad97d26af508ec6ba. CE01/CE06.

- glTF KHR_animation_pointer: existing floating-point property targets now accept signed/unsigned BYTE and SHORT outputs, normalized or raw. Decoder conversion precedes interpolation; node and morph sampling explicitly convert to float. Core non-pointer channel admission is unchanged. Integer/bool property targets, other extension paths, and UNSIGNED_INT output remain outside this subset.
- Vulkan: cap aggregate source vertices (including unused vertices) at 600,000 before light projection; reserve expanded 192-byte vertex records and 16/48-byte UV storage plus material uniforms before texture and holdout workspace allocation. Keep final actual payload checks. Logical admission policy, not physical VRAM measurement.
- Existing shader, material, directional-light and cache implementations preserved. No new media, test execution, native shader compilation, physical certification, release or source-closure claim. Native Vulkan feature parity and further renderer/lighting work remain open.

Review with exact fixtures: normalized signed/unsigned outputs, non-normalized integer outputs, float and integer CUBICSPLINE tangents, core channel rejection regression, oversized unused vertices, aggregate texture + geometry admission, legacy and extended clearcoat ABI. Reference: https://github.com/KhronosGroup/glTF/tree/main/extensions/2.0/Khronos/KHR_animation_pointer
