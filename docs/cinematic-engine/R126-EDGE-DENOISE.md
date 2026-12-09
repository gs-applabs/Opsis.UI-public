# R126 — original edge-aware denoising with exact temporal reuse

Base R125: 26b3506a7c5a07f4775a3eb312497c075b73eed6. Original implementation inspired by the bilateral-filter concept (Tomasi and Manduchi, DOI 10.1109/ICCV.1998.710815), not copied source or a fork. Four axial neighbors; maximum BGR channel distance, integer quadratic range weights with hard cutoff, bounded weighted average and strength blend. Not a complete bilateral implementation, AI denoiser, HDR or physical ray-tracing sampler. Reuses existing one-pixel-halo exact tile cache.

Integration: render_parallel.py --denoise-strength 0.65 --detail-strength 0.45 (both default 0). Denoise precedes sharpening; same order for preview and video. Each enabled filter caches two BGR frames per worker: 12,441,600 bytes at FHD or 49,766,400 at UHD per filter, excluding temporary arrays and other renderer allocations. No changes to approved wallpapers, UI, installer or default output.

Local tests: 19/19 combined R125 and R126, including 10 new tests. Exact Git blob identity verified for edge_denoise.py d880f9128054a4d7767d575c40058969dbe8a18a, test_r126_denoise.py 4e565a5a2b66a47d8228b947942dc7e5867a036f and R125 source/tests. Python local CPU, NumPy 2.3.5, OpenCV 4.13.0.

Four synthetic frames with localized movement, two OpenCV threads, strength 1:
- FHD: 1.723109 s without cache, 0.490427 s with cache, 3.51348x; final 39/40 tiles reused; MSE before 25.344532 after 7.545807.
- UHD: 6.048871 s without cache, 1.656427 s with cache, 3.65176x; final 134/135 tiles reused; MSE before 25.346401 after 7.533264.
- All cached and uncached frames exactly equal. MSE measured against clean synthetic two-color image, separate from moving rectangle timing. One timing run per resolution, not whole renderer acceleration; no real-world fidelity or physical AMD certification.

Benchmark script: python benchmark_r126_denoise.py [--uhd]. Windows/Ubuntu GitVM run 47510033062 pending final evidence. Integration code committed but no full production video execution certified. No new roadmap milestone: 55/75 remains.
