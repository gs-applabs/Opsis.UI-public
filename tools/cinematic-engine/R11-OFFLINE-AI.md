# R11 — offline AI authoring (optional)
Canonical repository: Opsis.UI. All shared source, test fixtures, CI evidence and authoring documentation belong here, not in the chat Library. Product-specific approved wallpapers and installer assets retain their existing product ownership; do not duplicate or re-encode them.

The new offline_ai.py adapter uses the installed Diffusers LTXImageToVideoPipeline with an explicitly reviewed, hash-pinned local safetensors model snapshot. No hosted inference, API key, automatic download, arbitrary Python model code or pickle checkpoint is used. It requires a working CUDA runtime and the optional dependencies. See https://huggingface.co/docs/diffusers/api/pipelines/ltx_video and https://huggingface.co/Lightricks/LTX-Video-0.9.5 for API/model information. Model licensing is checkpoint-specific; review rights before use or distribution. No checkpoint is bundled.

Commands (from tools/cinematic-engine):
```
python offline_ai.py capabilities
python offline_ai.py verify --model /local/snapshot --manifest /local/manifest.json
python offline_ai.py generate --model /local/snapshot --manifest /local/manifest.json --image approved-input.webp --prompt "subtle motion" --output drafts/test.webm
```
Manifest: pipeline (LTXImageToVideoPipeline), source (HTTPS), sourceCommit (40 hex), license, licenseReviewed (true only after actual review), licenseFile (relative), files (mapping of all local snapshot file paths to SHA256). Manifest itself lives outside model directory. Use a materialized snapshot, not symlinks. Requires model_index.json and safetensors. No model files or licenses are falsely marked reviewed.

Outputs are drafts at actual generated frame rate and duration; no artificial upsampling or seamless-loop claim. A full-size 30s/60fps approved video remains a separate production task. Real inference is NOT certified by a synthetic encode or a manifest test. Optional dependencies: torch, diffusers, transformers, accelerate, Pillow, sentencepiece, safetensors; install an appropriate CUDA PyTorch build first using its official instructions. No new dependency on the WPF product runtime.

R9 Windows smoke and full-duration 4K CPU fixture CI 46848905251 both passed. R10 UI CI 46850076409 and registry CI 46850076582 passed. Native OPSIS player/installer, external model rights, visual approval, full physical simulation and real local AI inference remain open.
