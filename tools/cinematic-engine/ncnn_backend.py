"""Explicit, offline NCNN adapters. No automatic download, GPU selection or approval."""
import argparse, hashlib, json, os, re, tempfile
from pathlib import Path
from PIL import Image
from safe_runner import bounded, require_new_paths, publish_outputs
from asset_registry import safe_path
from offline_ai import digest
from ai_input_snapshot import snapshot

MODELS={"realesrgan":{"realesr-animevideov3","realesrgan-x4plus","realesrgan-x4plus-anime","realesrnet-x4plus"},"rife":{"rife-v4.6","rife-v4","rife-v2.3","rife-anime"}}
SOURCES={"realesrgan":"https://github.com/xinntao/Real-ESRGAN-ncnn-vulkan","rife":"https://github.com/nihui/rife-ncnn-vulkan"}

def verify_bundle(root,manifest,kind):
    root=Path(root)
    if root.is_symlink() or not root.is_dir():raise ValueError("invalid bundle root")
    root=root.resolve();doc=json.loads(Path(manifest).read_text(encoding="utf-8"))
    if kind not in MODELS or doc.get("kind")!=kind or doc.get("source")!=SOURCES[kind] or not re.fullmatch(r"[a-f0-9]{40}",doc.get("sourceCommit","")):raise ValueError("invalid upstream identity")
    if doc.get("licenseReviewed") is not True or not doc.get("license") or not doc.get("modelLicense"):raise ValueError("explicit code and model license review required")
    files=doc["files"]
    if not isinstance(files,dict) or not files:raise ValueError("empty bundle inventory")
    actual=set()
    for path in root.rglob("*"):
        if path.is_symlink():raise ValueError("bundle symlink")
        if path.is_file():actual.add(path.relative_to(root).as_posix())
    if actual!=set(files):raise ValueError("bundle inventory mismatch")
    for rel,sha in files.items():
        if not isinstance(sha,str) or not re.fullmatch(r"[a-f0-9]{64}",sha) or digest(safe_path(root,rel))!=sha:raise ValueError("bundle digest mismatch: "+rel)
    executable=safe_path(root,doc["executable"])
    names={"realesrgan":"realesrgan-ncnn-vulkan","rife":"rife-ncnn-vulkan"}
    if executable.name not in (names[kind],names[kind]+".exe"):raise ValueError("unexpected executable name")
    model=doc["model"]
    if model not in MODELS[kind]:raise ValueError("unsupported model")
    rel=doc["modelDir"];path=Path(rel)
    if path.is_absolute() or ".." in path.parts or ":" in rel or "\\" in rel:raise ValueError("unsafe model directory")
    folder=(root/path).resolve()
    if not folder.is_relative_to(root) or not folder.is_dir():raise ValueError("missing model directory")
    if not any(folder.glob("*.param")) or not any(folder.glob("*.bin")):raise ValueError("missing NCNN model files")
    if kind=="rife" and folder.name!=model:raise ValueError("RIFE model directory mismatch")
    for key in ("licenseFile","modelLicenseFile"):
        if not safe_path(root,doc[key]).read_text(encoding="utf-8").strip():raise ValueError("empty license")
    return doc,executable,folder

def image_info(path):
    with Image.open(path) as im:
        if im.format not in ("PNG","WEBP","JPEG") or im.mode not in ("RGB","RGBA","L"):raise ValueError("unsupported image")
        w,h=im.size
        if not 1<=w<=3840 or not 1<=h<=2160 or w*h>8294400:raise ValueError("image budget exceeded")
        im.load()
        return w,h

def enhance(kind,root,manifest,source,output,second=None,scale=2,gpu=None,timeout=180):
    _guard(kind,output,gpu,timeout)
    return _enhance(kind,verify_bundle(root,manifest,kind),manifest,source,output,second,scale,gpu,timeout)

def _guard(kind,output,gpu,timeout):
    if type(gpu) is not int or not -1<=gpu<=15 or (kind=="realesrgan" and gpu<0):raise ValueError("explicit supported GPU/device ID required")
    if os.environ.get("OPSIS_CPU_ONLY")=="1" and gpu!=-1:raise RuntimeError("GPU execution forbidden in CPU-only mode")
    if type(timeout) is not int or not 1<=timeout<=600:raise ValueError("invalid timeout")
    output=Path(output)
    if output.is_symlink():raise FileExistsError("output symlink")
    output=output.resolve()
    if output.suffix.lower()!=".webp":raise ValueError("output must be WebP")
    side=output.with_suffix(".json");require_new_paths((output,side))
    return output,side

def _enhance(kind,bundle,manifest,source,output,second=None,scale=2,gpu=None,timeout=180):
    output,side=_guard(kind,output,gpu,timeout)
    doc,exe,models=bundle
    source=Path(source);first,first_sha=snapshot(source);w,h=first.size
    input_hashes=[first_sha]
    if kind=="realesrgan":
        if second is not None or scale not in (2,3,4) or (doc["model"]!="realesr-animevideov3" and scale!=4):raise ValueError("unsupported upscale specification")
        target=(w*scale,h*scale)
        if target[0]>3840 or target[1]>2160:raise ValueError("upscale exceeds 4K budget")
    else:
        if second is None:raise ValueError("second source required")
        second=Path(second);second_image,second_sha=snapshot(second)
        if second_image.size!=(w,h):raise ValueError("input size mismatch")
        input_hashes.append(second_sha)
        target=(w,h)
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".opsis-ncnn-",dir=output.parent) as tmp:
        stage=Path(tmp);a=stage/"a.png";b=stage/"b.png";raw=stage/"result.png";out=stage/"result.webp";meta=stage/"result.json"
        first.save(a)
        if kind=="realesrgan":
            cmd=[str(exe),"-i",str(a),"-o",str(raw),"-m",str(models),"-n",doc["model"],"-s",str(scale),"-t","64","-g",str(gpu),"-j","1:1:1","-f","png"]
        else:
            second_image.save(b)
            cmd=[str(exe),"-0",str(a),"-1",str(b),"-o",str(raw),"-m",str(models),"-g",str(gpu),"-j","1:1:1","-s","0.5"]
        result=bounded(cmd,exe.parent,stage/"process.log",timeout,cpu_only=gpu==-1)
        if result.returncode!=0:raise RuntimeError("NCNN backend failed: "+result.stdout[-1000:])
        if raw.is_symlink() or not raw.is_file() or image_info(raw)!=target:raise ValueError("invalid inference output")
        with Image.open(raw) as im:
            rgb=im.convert("RGB")
            if rgb.getbbox() is None:raise ValueError("all-black inference result requires review")
            rgb.save(out,"WEBP",lossless=True)
        report={"schema":1,"backend":kind,"model":doc["model"],"sourceCommit":doc["sourceCommit"],"manifestSHA256":digest(manifest),"inputSHA256":input_hashes,"outputSHA256":digest(out),"width":target[0],"height":target[1],"gpuId":gpu,"frameProvenance":"AI-upscaled" if kind=="realesrgan" else "AI-interpolated-midpoint","nativeFrame":False,"interpolated":kind=="rife","approved":False,"installerEligible":False,"manualVisualReviewRequired":True}
        meta.write_text(json.dumps(report,indent=2),encoding="utf-8")
        publish_outputs(((out,output),(meta,side)))
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("kind",choices=MODELS)
    for k in ("bundle","manifest","input","output"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--second",type=Path);p.add_argument("--scale",type=int,default=2);p.add_argument("--gpu",type=int,required=True)
    a=p.parse_args();print(json.dumps(enhance(a.kind,a.bundle,a.manifest,a.input,a.output,a.second,a.scale,a.gpu),indent=2))
