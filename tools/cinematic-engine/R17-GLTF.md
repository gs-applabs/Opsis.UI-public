# R17 — glTF compatibility and linear-light texture sampling
Canonical repository Opsis.UI. No new wallpapers or external AI weights.

* Per-texture REPEAT, CLAMP_TO_EDGE, MIRRORED_REPEAT, independent S/T, nearest or bilinear base-level sampling. glTF minFilter is validated but mipmaps and derivative-based minification are not yet implemented; the magFilter selects the base-level approximation.
* sRGB base/emissive texels are decoded before interpolation; alpha, normal, metallic/roughness and occlusion stay linear. Old repeat defaults remain for procedural materials.
* Dense, implicit zero and sparse accessors (unsigned strictly increasing sparse indices, bounded view/stride/alignment, 128 MiB per accessor admission ceiling). Sparse values replace base values before normalization. Not a complete glTF validator or global allocation bound. MAT4 with non-32-bit components is rejected.
* Reject non-integer mesh indices rather than truncating.
* Existing GLB fixtures and approved assets remain unchanged. The earlier rejection test for CLAMP_TO_EDGE now rejects an invalid enum instead.
* Tests cover actual GLB sampler import, sample values, sparse overlays and malformed buffers. Remaining: vertex color, tangent attributes, TEXCOORD_1, texture transforms, mipmapping, additional extensions and full third-party conformance. GPU rendering and actual AMD inference are separate.

External test fixture: Khronos SimpleSparseAccessor, exact embedded source, original license and README, source commit e124e8d8d7330a5372bc2b4d00d39a4a9d7997ea. Its README mentions CC0 but the LICENSE and legal section state CC-BY-4.0; retain attribution and use the more restrictive license for the test fixture only. Conversion to GLB occurs in the test temporary directory. No production authorization.
