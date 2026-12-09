# R20 local candidate gate
This is a fixed acceptance boundary for the CPU test package, not final product release.
1. Current source revision passes complete CPU quick suite on Windows and Ubuntu, with zero skipped tests; external Fox, MorphCube, SparseAccessor fixtures and FHD encode pass.
2. Current R20 synthetic 3840x2160 60fps 30s fixture passes full decode/cadence validation, 1800 frames. Includes new slab/combustion. Visual review remains mandatory; not final wallpaper.
3. No new dependencies, no changed approved media, no elevated execution or GPU in CPU quick/full.
4. Only after these gates, freeze the exact source SHA and give user a CPU-first ZIP. AMD model/ROCm tests remain explicitly hardware-dependent. No automatic changes to user's drivers.
5. Existing original feature requirements remain tracked separately: GPU renderer, compound rigid bodies, coupled hydro, advanced optics/fire beyond supported reduced subset, AI upscaling/interpolation and actual inference, native player/installer, originality audit. These are not silently reclassified as complete. No new scope before fixed gate.

## R22 evidence update
CPU quick and full technical criteria now passed on fixed R21 source and unchanged R20 renderer respectively. Full 4K is synthetic, not a wallpaper approval. R22 packaging must independently validate the evidence and source manifest before handoff. No new scope or dependencies.
