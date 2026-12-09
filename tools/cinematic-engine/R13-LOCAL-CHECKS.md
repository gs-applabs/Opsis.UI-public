# R13 — local Windows and external GPU notebook certification

Use a complete trusted checkout of this private repository. Download Source ZIP from GitHub after signing in, extract it, and open tools/cinematic-engine. Do not copy just the BAT; Python modules, fixtures and requirements must remain together.

Windows prerequisites: Python 3.11 x64 (https://www.python.org/downloads/), FFmpeg with libvpx-vp9 and ffprobe on PATH (https://ffmpeg.org/download.html). No administrator access needed for the script. It does not change execution policy, install drivers, upload files or modify approved assets. If Windows blocks the PS1, review the script and run local_certify.py directly with Python; do not weaken system policy.

Double-click RUN-CHECKS.bat. Option 1 installs normal dependencies in a dedicated per-user venv and runs all unit tests, real external fixtures and one-second FHD encode. Option 2 repeats quick checks without installing dependencies. Option 3 adds 30-second 4K. Option 4 checks the runtime but returns BLOCKED when no reviewed checkpoint is provided. Logs, reports and synthetic video are under %LOCALAPPDATA%/OpsisUI/CinematicChecks/<timestamp>. Exit 0 means required checks pass; exit 1 means fail/blocked; setup errors may have other exit codes. Unit test log must be checked for skips.

For real AI, install a CUDA-enabled PyTorch build suitable for your driver following https://pytorch.org/get-started/locally/ in the dedicated venv (or use -Python with an existing compatible environment). Install requirements-ai.txt in that same environment. Obtain a compatible local LTX Diffusers snapshot from its official source, review the checkpoint-specific license and prepare its manifest using R12-PRODUCTION.md. No multi-GB weights are bundled. From cmd:
```
RUN-CHECKS.bat -Mode gpu -Model "D:\models\ltx" -Manifest "D:\models\ltx-manifest.json"
```
For a different environment, supply -Python "D:\venv\Scripts\python.exe". GPU test creates a small 256x256, 9-frame, 24 FPS synthetic draft (8 inference steps), not a 60 FPS wallpaper. May fail for incompatible model, dependencies or memory; no fallback masquerades as AI.

## Free external notebook route
Colab (https://colab.research.google.com/) and Kaggle (https://www.kaggle.com/code) offer quota-limited GPU sessions; availability not guaranteed. Sign in, choose GPU runtime, upload/extract the private source ZIP into the session only if authorized to use that provider. Do not expose GitHub tokens or private source in a public notebook. Use an existing CUDA PyTorch runtime, install requirements.txt, requirements-ai.txt and FFmpeg if absent. Place a reviewed local model and manifest in the session. Run:
```
python local_certify.py --mode gpu --model /path/to/ltx --manifest /path/to/manifest.json --output /tmp/opsis-gpu-check
```
CPU quick/full use the same runner. No paid instances provisioned, no GPU notebook actually launched by this commit. No automatic transfer to repository. Review local summary.json and logs for personal paths or secrets before returning results; commit sanitized reports via GitHub if desired. Large model weights are external runtime dependencies, not ordinary Git blobs. Keep approved media unchanged.

The CUDA arithmetic check actually executes and synchronizes a small tensor on the GPU, independently of model inference. To certify the already approved Mechanical Time media, supply the existing WebM and its repository approval file:

```bat
RUN-CHECKS.bat -Mode quick -Media "D:\\wallpapers\\OPSIS-Mechanical-Time-R2-FHD-30s.webm" -Approval "mechanical-approval-r10.json"
```
This does not re-encode or install the media.

## AMD Radeon (R13 AMD update)
PyTorch ROCm/HIP uses torch.cuda device API; report distinguishes gpuBackend=rocm from cuda. No NVIDIA driver or CUDA toolkit is required for ROCm. Check the exact GPU, operating system, driver and supported Python version at https://rocm.docs.amd.com/projects/radeon-ryzen/en/latest/docs/compatibility/compatibilityrad/windows/windows_compatibility.html and https://rocm.docs.amd.com/projects/radeon-ryzen/en/latest/docs/install/installryz/windows/install-pytorch.html. Current Windows ROCm wheels may require Python 3.12 rather than the default CPU-test Python 3.11. Use a separate compatible venv and -Python path. Option 5 (probe) performs actual PyTorch GPU arithmetic without model weights; unsupported devices are BLOCKED. Run GPU-INFO.bat first to identify display adapter and driver, no Python required. Hardware detection does not prove ROCm or LTX compatibility; no AMD hardware inference has yet been verified. No automatic driver installation.

## R15 safe local defaults
Quick and full use CPU-only diagnostics, no GPU driver utility or torch import. Hardware encoding/compute is opt-in via probe/gpu. Setup installs pinned CPU dependencies into a versioned per-user venv only. No driver installation, execution-policy change, or automatic model download. See R15-SAFE-LOCAL.md.
