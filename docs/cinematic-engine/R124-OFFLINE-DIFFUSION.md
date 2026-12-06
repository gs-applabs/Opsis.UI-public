# R124 — offline diffusion still-image authoring
Base: R123 (e7f1512ec1b586450b9680d12c1c463b7f5b39a2). Independent of UI 0.6.1.
New adapter: sd_cpp_backend.py. Upstream: https://github.com/leejet/stable-diffusion.cpp (MIT runtime; checkpoints have separate licenses). Reviewed upstream SD/SDXL model guide, backend assignment guide and CLI README. No upstream binaries or model weights redistributed in this pass.
 
## Contract
Authoring only; local subprocess, explicit CPU or Vulkan device (e.g. vulkan0), --autodl off, no external service/API key, no server. Actual GPU/device use and model quality still require evidence. The CLI flags are version-specific; the manifest must pin the reviewed build supporting them. Automatic download is disabled, not an OS-level network sandbox. Do not execute untrusted binaries or manifests. GPU headroom/identity, renderer parity, real inference and model distribution rights are not yet certified.
 
The bundle must be a dedicated directory containing exactly the manifest inventory, with an externally trusted manifest SHA-256. Keep manifest outside bundle. Required manifest keys: source (exact upstream URL), sourceCommit (40 lowercase hex), codeLicense (MIT), codeLicenseFile, modelSource (HTTPS), modelRevision (40 lowercase hex), modelLicense, modelLicenseFile, licenseReviewed (true only after actual review), executable (sd-cli or sd-cli.exe), model (.safetensors or .gguf), files (relative path -> SHA-256 for each file, including DLLs and license files). Verify independently acquired build and model provenance; a self-generated digest is not independent proof of authenticity. No automatic fetching or license approval.
 
Example invocation from tools/cinematic-engine (replace placeholders with reviewed local paths and the independently trusted hash):
 
    python sd_cpp_backend.py --bundle PATH --manifest MANIFEST.json --manifest-sha256 TRUSTED_SHA256 --backend cpu --prompt "photorealistic alpine lake, natural sunrise, realistic water reflections" --width 1280 --height 720 --steps 30 --seed 42 --output drafts/lake.webp
 
Outputs lossless RGB WebP and provenance JSON, no overwrite, no automatic approval. A generated still may be supplied as an input to the existing LTX image-to-video adapter; output may be evaluated with existing Real-ESRGAN and RIFE sequence adapters. These are separate stages, not an end-to-end certified automated workflow. FHD draft dimensions are accepted (1920x1080); 4K native still generation is not implemented here. Existing approved wallpapers and production queue remain unchanged.
 
## Evidence
12 contract tests authored, mock CLI subprocess (not real diffusion). GitVM workflow 47508444439 at e28b9f71d3080ed5be41b091db69da32a4a441aa reports failure for Windows and Ubuntu, with no job steps and both job log blobs unavailable (404 BlobNotFound). No test pass asserted. No physical AMD test, model acquisition, generated wallpaper or new release milestone. Keep existing progress at 55/75 pending verified gates.
