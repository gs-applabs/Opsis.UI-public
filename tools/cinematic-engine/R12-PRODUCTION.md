# R12 — production admission and offline model preparation

All shared work is committed in Opsis.UI. No new chat Library files, hosted AI, images or wallpapers. Existing approved assets and exclusions unchanged.

- release_gate.py: ties an approval to the current canonical queue validation SHA256 (not historical prototype SHA), rejects excluded/held scenes, probes VP9/yuv420p, 1080p or 4K, 60 FPS, exactly one video stream and whole-second 30–60s duration; then runs existing full technical decode/cadence/seam diagnostics. Does not grant approval or certify native player/installer. Run against trusted, version-controlled queue and approval files. Manual visual review remains mandatory.
- model_manifest.py: prepares complete local inventory, verifies basic safetensors header/offset layout and allowed file types, records license/provenance, leaves licenseReviewed false. No download or inference. A human must review the actual checkpoint license. verify_prepared adds structural checks to existing R11 manifest verification. It is not a full safetensors parser or model compatibility check.
- Test fixtures are synthetic, not actual AI models. CI exercises positive/negative admission logic and actual short WebM rejection. Full approved media is not present in the shared checkout; production admission is not certified against that media yet.
- R11 GPU execution remains blocked; no claim of actual AI inference. Native installer invocation of the new gate is still outstanding.

Commands:
```
python model_manifest.py --model /local/snapshot --manifest /local/manifest.json --source https://example.org/model --revision <40-hex-revision> --license <actual-license> --license-file LICENSE.txt
python release_gate.py --queue production-queue.json --scene cinematic-14 --media /local/approved.webm --approval mechanical-approval-r10.json --report /local/admission.json
python -m unittest -v test_r12
```

The legacy R10 admission function now enforces the same canonical queue digest, including held/excluded flags. The actual R11 generate path invokes verify_prepared once the runtime is available. These checks do not replace checkpoint review or validation by the underlying safetensors loader.
