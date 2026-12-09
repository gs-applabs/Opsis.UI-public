# R14 — hardware video encoding diagnostics
All source and permanent reports live in Opsis.UI. No new wallpapers or AI weights.
encoder_probe.py distinguishes FFmpeg advertised encoders from actual encode/decode success. It tests a 24-frame synthetic clip for CPU VP9, AMD AMF H.264/HEVC/AV1, and optionally NVIDIA NVENC / Intel QSV. A driver or device failure is recorded, never silently replaced by CPU. AMF H.264/HEVC/AV1 are not VP9, and cannot replace the existing wallpaper format. A successful encoder probe is not a GPU rendering or AI inference certificate. Temporary synthetic media is removed; only JSON evidence remains. No driver installation or system changes.
Run from the engine directory:
```
python encoder_probe.py --vendor amd --report encoder-report.json
```
RUN-CHECKS.bat quick/full/probe also records encoder-report.json in its new diagnostics directory. The CPU VP9 smoke is required; unavailable hardware encoders are reported separately and do not invalidate CPU rendering. For AMD inference follow the exact supported ROCm/PyTorch matrix in R13-LOCAL-CHECKS.md. An actual Radeon device and compatible runtime remain necessary.

GPU-INFO.bat creates a minimal JSON inventory under %LOCALAPPDATA%/OpsisUI/GPU-INFO.json (adapter names, driver versions, Windows build only; no automatic upload). Do not use the 32-bit WMI AdapterRAM property for large VRAM values. The PyTorch runtime probe additionally reports total and currently free VRAM if available. Mocked ROCm/CUDA tests validate detection logic, not real GPU execution.
