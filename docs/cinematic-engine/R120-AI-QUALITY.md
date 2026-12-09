# R120 — repeatable AI quality reference suite

Four original procedural fixtures (256x144) with ground truth midpoint, two endpoint frames, 128x72 area-downsampled input and both non-neural baselines. 24 PNGs plus inventory. Evaluate existing NCNN candidate sidecars and SHA256-pinned bytes with RGB MSE, MAE, PSNR, gradient residual, and separate changing/stable pixel errors. The manifest hash is reported; retain the independently generated manifest as the trusted reference. No cryptographic proof that a sidecar was actually created by a physical GPU. Supports RIFE and Real-ESRGAN 2x candidates (the latter currently requires the animevideov3 model for 2x); not a general 4x benchmark or video temporal certification.

Local Python 3.13 tests: 11/11 passed in 1.889 seconds. Tests use exact target as controlled fixture, not trained-model inference. Source Git blobs e70305002ce0d96ccc7d2c84c249c7384180a6ec and 158d0a576ec80bbc06c6f7231a9c62a619d6fb7b. Generated fixture manifest SHA256 de3208009e3d2d1a01f70d34068af802463e2b5b6daec6cd449db81c66c4220b. Manifest byte identity is environment-specific (PNG encoder versions). Actual baseline PSNR dB (SR / midpoint): subpixel 42.1646 / 38.8527; occlusion 40.1906 / 29.2232; fine-detail 24.7986 / 19.6367; static 42.1646 / exact. No claims of model improvement.

Generate: python ai_quality_benchmark.py prepare --folder fixtures-r120
Run the existing reviewed NCNN adapter for each case with low.png for SR or first.png + second.png for RIFE, naming output CASE.webp with its matching JSON report in a separate folder. Use reviewed digest-pinned bundle and explicit GPU index. Evaluate: python ai_quality_benchmark.py evaluate --folder fixtures-r120 --outputs candidates --kind rife --report rife-quality.json

Do not present any fixture result as final visual approval, license review, complete feature parity or production admission. No new milestone closed; 55/75 remains. Existing approved wallpaper and renderer unchanged.
