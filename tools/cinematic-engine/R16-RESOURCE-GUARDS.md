# R16 — bounded PBR raster and resource guards
All shared source and reports remain in Opsis.UI. No production wallpapers changed.

- PBR coverage is rasterized in 256x256 tiles by default, both for shadow maps and camera triangles. This bounds per-triangle temporary array size (not total render memory). Depth buffer, texture arrays and transparent fragment lists still scale with resolution/scene complexity. The existing 4-million transparent fragment limit remains.
- CPU quick/full require known available physical RAM of at least 1/4 GiB respectively and stop before 4K if any required earlier check fails. Linux root cgroup v2 limits are considered where present. These are conservative gates, not guarantees of sufficient resources.
- Real AI inference requires a reviewed snapshot, free RAM at least weights size + 2 GiB (or larger output-frame allowance), free VRAM at least 4 GiB for tiny smoke or 8 GiB for other dimensions. These are preliminary project safeguards, not official LTX minimum specifications. Unknown/low readings block inference. Model initialization and inference can still fail or exceed memory. No automatic retries or CPU fallback.
- AI output uses a unique temporary directory and no-clobber publication; metadata and draft media are staged together. No automatic approval. No real GPU inference verified.
- Unit tests cover tile coverage and equivalence, 4K tile bounds, memory limits and existing output protection. R15 Windows/Linux quick CI 46857099386 passed before these changes. Current R16 CI must pass before calling this a local test candidate.
