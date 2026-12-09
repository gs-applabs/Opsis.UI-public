"""R124: local stable-diffusion.cpp still-image authoring; no network service.
Only reviewed, hash-pinned local bundles are admitted. Results are drafts.
"""
import argparse, hashlib, json, os, re, tempfile
from pathlib import Path
from PIL import Image
from asset_registry import safe_path
from safe_runner import bounded, require_new_paths, publish_outputs
from resource_guard import available_ram, GIB

SOURCE = "https://github.com/leejet/stable-diffusion.cpp"
HEX = re.compile(r"[0-9a-f]{64}")
REV = re.compile(r"[0-9a-f]{40}")

def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def verify(root, manifest, trusted_sha):
    root, manifest = Path(root), Path(manifest)
    if root.is_symlink() or not root.is_dir() or manifest.is_symlink():
        raise ValueError("invalid bundle or manifest")
    root = root.resolve()
    raw = manifest.read_bytes()
    if not HEX.fullmatch(trusted_sha) or hashlib.sha256(raw).hexdigest() != trusted_sha:
        raise ValueError("trusted manifest digest mismatch")
    d = json.loads(raw)
    if d.get("source") != SOURCE or not REV.fullmatch(d.get("sourceCommit", "")):
        raise ValueError("unapproved runtime source")
    if d.get("licenseReviewed") is not True or d.get("codeLicense") != "MIT" or not d.get("modelLicense"):
        raise ValueError("code and model license review required")
    if not d.get("modelSource", "").startswith("https://") or not REV.fullmatch(d.get("modelRevision", "")):
        raise ValueError("model provenance missing")
    files = d.get("files")
    if not isinstance(files, dict) or not files:
        raise ValueError("missing inventory")
    actual = set()
    for p in root.rglob("*"):
        if p.is_symlink() or getattr(p, "is_junction", lambda:False)():
            raise ValueError("bundle links forbidden")
        if p.is_file(): actual.add(p.relative_to(root).as_posix())
    if actual != set(files):
        raise ValueError("bundle inventory mismatch")
    for rel, sha in files.items():
        if not isinstance(sha, str) or not HEX.fullmatch(sha) or digest(safe_path(root, rel)) != sha:
            raise ValueError("file digest mismatch: " + rel)
    exe = safe_path(root, d["executable"])
    model = safe_path(root, d["model"])
    if exe.name not in ("sd-cli", "sd-cli.exe") or model.suffix.lower() not in (".safetensors", ".gguf"):
        raise ValueError("unsupported runtime or checkpoint format")
    for key in ("codeLicenseFile", "modelLicenseFile"):
        if not safe_path(root, d[key]).read_text(encoding="utf-8").strip():
            raise ValueError("empty license text")
    return d, exe, model

def validate(width, height, steps, seed, backend, timeout, prompt):
    if any(type(x) is not int for x in (width,height,steps,seed,timeout)):
        raise ValueError("integer parameters required")
    if not (256 <= width <= 1920 and 256 <= height <= 1088 and width % 8 == height % 8 == 0 and width*height <= 1920*1088):
        raise ValueError("unsupported draft dimensions")
    if not (1 <= steps <= 100 and 0 <= seed <= 2**31-1 and 1 <= timeout <= 3600):
        raise ValueError("unsupported inference settings")
    if not re.fullmatch(r"cpu|vulkan(?:[0-9]|1[0-5])", backend):
        raise ValueError("explicit CPU or Vulkan device required")
    if backend != "cpu" and os.environ.get("OPSIS_CPU_ONLY") == "1":
        raise RuntimeError("GPU forbidden in CPU-only mode")
    if not isinstance(prompt,str) or not 1 <= len(prompt.strip()) <= 2000 or "\0" in prompt or prompt.lstrip().startswith("-"):
        raise ValueError("invalid prompt")

def generate(root, manifest, trusted_sha, output, prompt, width=1280, height=720, steps=30, seed=42, backend="cpu", timeout=1800):
    validate(width,height,steps,seed,backend,timeout,prompt)
    output = Path(output)
    if output.suffix.lower() != ".webp":
        raise ValueError("draft output must be WebP")
    side = output.with_suffix(".json")
    require_new_paths((output,side))
    d, exe, model = verify(root,manifest,trusted_sha)
    ram = available_ram()
    minimum = model.stat().st_size + 2*GIB + width*height*64
    if ram is None or ram < minimum:
        raise RuntimeError("insufficient or unknown RAM for local inference")
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".opsis-sd-",dir=output.parent) as tmp:
        stage = Path(tmp).resolve()
        raw, webp, meta = stage/"draft.png", stage/"draft.webp", stage/"draft.json"
        cmd = [str(exe), "-m",str(model), "-p",prompt,"-W",str(width),"-H",str(height),
               "--steps",str(steps),"--seed",str(seed),"--backend",backend,
               "--autodl","off","-o",str(raw)]
        # No shell, server, URL or model download; runtime is explicitly selected.
        result = bounded(cmd,exe.parent,stage/"process.log",timeout,cpu_only=backend=="cpu")
        if result.returncode:
            raise RuntimeError("local diffusion failed: "+result.stdout[-1000:])
        if raw.is_symlink() or not raw.is_file() or raw.stat().st_size > 32*1024*1024:
            raise ValueError("missing or oversized inference output")
        with Image.open(raw) as im:
            if im.format != "PNG" or im.size != (width,height):
                raise ValueError("unexpected generated image format or dimensions")
            rgb = im.convert("RGB")
            if all(lo==hi for lo,hi in rgb.getextrema()):
                raise ValueError("uniform image requires review")
            rgb.save(webp,"WEBP",lossless=True)
        verify(root,manifest,trusted_sha)
        report = {"schema":1,"backendRequested":backend,"hardwareCertified":False,
                  "runtimeSource":SOURCE,"runtimeRevision":d["sourceCommit"],
                  "modelSource":d["modelSource"],"modelRevision":d["modelRevision"],
                  "manifestSHA256":trusted_sha,"outputSHA256":digest(webp),
                  "promptSHA256":hashlib.sha256(prompt.encode()).hexdigest(),
                  "width":width,"height":height,"seed":seed,"steps":steps,
                  "provenance":"AI-generated-still","approved":False,
                  "installerEligible":False,"manualVisualReviewRequired":True}
        meta.write_text(json.dumps(report,indent=2),encoding="utf-8")
        publish_outputs(((webp,output),(meta,side)))
    return report

if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("bundle","manifest","output"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--manifest-sha256",required=True)
    p.add_argument("--prompt",required=True)
    p.add_argument("--backend",required=True)
    for name,value in (("width",1280),("height",720),("steps",30),("seed",42),("timeout",1800)):
        p.add_argument("--"+name,type=int,default=value)
    a=p.parse_args()
    print(json.dumps(generate(a.bundle,a.manifest,a.manifest_sha256,a.output,a.prompt,a.width,a.height,a.steps,a.seed,a.backend,a.timeout),indent=2))
