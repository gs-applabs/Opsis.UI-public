"""Optional, offline LTX image-to-video authoring. Outputs are unapproved drafts."""
import argparse, hashlib, importlib.util, json, os, re, shutil, subprocess, tempfile
from safe_runner import require_new_paths,publish_outputs
from resource_guard import require_ai_headroom
from pathlib import Path
from asset_registry import safe_path, SHA256

def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def verify_model(root, manifest):
    root = Path(root).resolve()
    doc = json.loads(Path(manifest).read_text(encoding="utf-8"))
    if doc.get("pipeline") != "LTXImageToVideoPipeline":
        raise ValueError("unsupported pipeline")
    if not re.fullmatch(r"[0-9a-f]{40}", doc.get("sourceCommit", "")):
        raise ValueError("model revision must be pinned")
    if not doc.get("source", "").startswith("https://") or not doc.get("license"):
        raise ValueError("missing model provenance or license")
    if doc.get("licenseReviewed") is not True:
        raise ValueError("model license requires explicit author review")
    files = doc["files"]
    if not isinstance(files, dict) or not files:
        raise ValueError("empty model manifest")
    actual = set()
    for p in root.rglob("*"):
        if p.is_symlink():
            raise ValueError("symlinks not allowed in model snapshot")
        if p.is_file():
            actual.add(p.relative_to(root).as_posix())
    if actual != set(files):
        raise ValueError("model snapshot inventory mismatch")
    for rel, expected in files.items():
        p = safe_path(root, rel)
        if p.suffix.lower() in {".bin", ".pt", ".pth", ".ckpt", ".pkl", ".pickle", ".py", ".so", ".dll", ".exe"}:
            raise ValueError("unsafe model file format")
        if not SHA256.fullmatch(expected) or digest(p) != expected:
            raise ValueError("model digest mismatch: " + rel)
    idx = json.loads(safe_path(root, "model_index.json").read_text(encoding="utf-8"))
    if idx.get("_class_name") not in {"LTXPipeline", "LTXImageToVideoPipeline"}:
        raise ValueError("incompatible model index")
    for key, value in idx.items():
        if not key.startswith("_") and isinstance(value, list) and value[0] not in {"diffusers", "transformers", None}:
            raise ValueError("unapproved component library")
    if not any(x.endswith(".safetensors") for x in files):
        raise ValueError("no safetensors weights")
    safe_path(root, doc["licenseFile"])
    if not safe_path(root, doc["licenseFile"]).read_text(encoding="utf-8").strip():
        raise ValueError("empty license")
    return doc

def capabilities(cpu_only=False, *, gpu_index=None, expected_gpu_name=None):
    cpu_only = bool(cpu_only or os.environ.get("OPSIS_CPU_ONLY") == "1")
    info = {k: importlib.util.find_spec(k) is not None for k in ("torch", "diffusers", "transformers", "accelerate", "PIL")}
    info.update({k: bool(shutil.which(k)) for k in ("ffmpeg", "ffprobe")})
    info.update(cuda=False, gpuAvailable=False, gpuBackend="none", cpuOnly=cpu_only)
    if info["torch"] and not cpu_only:
        try:
            import torch
            from ai_gpu_selection import probe_torch_device
            info.update(probe_torch_device(torch, gpu_index, expected_gpu_name))
        except Exception as exc:
            info["torchError"] = str(exc)
    info["runtimeReady"] = all(info[k] for k in ("torch","diffusers","transformers","accelerate","PIL","ffmpeg","ffprobe","cuda","gpuAvailable")) and info["gpuBackend"] in ("rocm","cuda") and not info.get("torchError")
    info["inferenceCertified"] = False
    return info

def validate_spec(width, height, frames, fps, steps):
    if any(type(x) is not int for x in (width,height,frames,fps,steps)):
        raise ValueError("integer inference settings required")
    if not (256 <= width <= 1280 and 256 <= height <= 1280 and width%32==height%32==0):
        raise ValueError("LTX dimensions must be multiples of 32 within 256..1280")
    if not (9 <= frames <= 257 and (frames-1)%8==0):
        raise ValueError("LTX frame count must be 8n+1, between 9 and 257")
    if not (1 <= fps <= 60 and 1 <= steps <= 100):
        raise ValueError("invalid fps or inference steps")

def encode_draft(frames, output, width, height, fps, *, timeout=1800):
    from PIL import Image
    if (type(timeout) is not int or not 1<=timeout<=7200 or
            any(type(x) is not int for x in (width,height,fps)) or
            not 1<=fps<=60 or not 2<=width<=1280 or not 2<=height<=1280 or
            width%2 or height%2 or not 1<=len(frames)<=257):
        raise ValueError("invalid bounded draft settings")
    raw_bytes=len(frames)*width*height*3
    if raw_bytes>1280*1280*3*257:
        raise ValueError("draft frame budget exceeded")
    output = Path(output)
    if output.suffix.lower() != ".webm":
        raise ValueError("draft must be WebM")
    output.parent.mkdir(parents=True, exist_ok=True)
    require_new_paths((output,output.with_suffix('.json')))
    import time
    deadline=time.monotonic()+timeout
    def remaining():
        seconds=deadline-time.monotonic()
        if seconds<=0:raise TimeoutError("AI draft encoding deadline exceeded")
        return seconds
    if shutil.disk_usage(output.parent).free<raw_bytes+512*1024**2:
        raise RuntimeError("insufficient AI draft staging disk")
    with tempfile.TemporaryDirectory(prefix='.opsis-ai-',dir=output.parent) as stage:
        temp=Path(stage)/'draft.webm';raw=Path(stage)/'frames.rgb'
        with raw.open('xb') as f:
            for im in frames:
                remaining()
                if not isinstance(im, Image.Image) or im.size != (width,height):
                    raise ValueError("unexpected native frame size")
                f.write(im.convert("RGB").tobytes())
        if raw.stat().st_size!=raw_bytes:raise RuntimeError("draft raw frame count mismatch")
        subprocess.run(["ffmpeg","-v","error","-xerror","-nostdin","-n","-f","rawvideo","-pix_fmt","rgb24","-s",f"{width}x{height}","-r",str(fps),"-i",str(raw),"-an","-c:v","libvpx-vp9","-pix_fmt","yuv420p","-crf","23","-b:v","0","-deadline","good","-cpu-used","4","-threads","2","-frames:v",str(len(frames)),"-fs",str(512*1024**2),str(temp)],check=True,timeout=remaining(),stdin=subprocess.DEVNULL)
        if not 0<temp.stat().st_size<512*1024**2:raise RuntimeError("draft media budget exceeded")
        report = json.loads(subprocess.check_output(["ffprobe","-v","error","-count_frames","-select_streams","v:0","-show_entries","stream=codec_name,width,height,r_frame_rate,nb_read_frames","-of","json",str(temp)],timeout=remaining(),stdin=subprocess.DEVNULL))
        s = report["streams"][0]
        if (s["codec_name"],s["width"],s["height"],s["r_frame_rate"],int(s["nb_read_frames"])) != ("vp9",width,height,f"{fps}/1",len(frames)):
            raise ValueError("draft stream mismatch")
        subprocess.run(["ffmpeg","-v","error","-xerror","-nostdin","-threads","2","-i",str(temp),"-f","null","-"],check=True,timeout=remaining(),stdin=subprocess.DEVNULL)
        remaining()
        publish_outputs(((temp,output),))
        return {"sha256":digest(output),"width":width,"height":height,"nativeFps":fps,"decodedFrames":len(frames),"durationSeconds":len(frames)/fps,"approved":False,"installerEligible":False,"seamlessLoopCertified":False,"interpolated":False}

def generate(root, manifest, image, prompt, output, width=704, height=512, frames=97, fps=24, steps=30, seed=42, *, gpu_index=None, expected_gpu_name=None, expected_manifest_sha256=None):
    validate_spec(width,height,frames,fps,steps)
    if type(seed) is not int or not 0<=seed<=2**63-1:
        raise ValueError("invalid inference seed")
    if not isinstance(prompt,str) or not prompt.strip() or len(prompt)>4096:
        raise ValueError("invalid inference prompt")
    from ncnn_chain_contract import verify_manifest_pin
    from ai_inference_evidence import DenoisingEvidence, frame_evidence
    manifest_sha = verify_manifest_pin(manifest, expected_manifest_sha256)
    model = verify_model(root, manifest)
    info = capabilities(gpu_index=gpu_index,expected_gpu_name=expected_gpu_name)
    if not info["runtimeReady"]:
        raise RuntimeError("offline AI runtime unavailable: "+json.dumps(info))
    # Real inference also requires structural checks on the reviewed snapshot.
    from model_manifest import verify_prepared
    model = verify_prepared(root, manifest)
    if not prompt.strip():
        raise ValueError("prompt required")
    output=Path(output)
    if output.resolve().is_relative_to(Path(root).resolve()) or output.with_suffix('.json').resolve().is_relative_to(Path(root).resolve()):
        raise ValueError('draft must be outside model snapshot')
    if output.suffix.lower()!='.webm':raise ValueError('draft must be WebM')
    require_new_paths((output,output.with_suffix('.json')))
    model_bytes=sum((Path(root)/rel).stat().st_size for rel in model['files'] if rel.endswith('.safetensors'))
    budget=require_ai_headroom(info,model_bytes,width,height,frames)
    output.parent.mkdir(parents=True,exist_ok=True)
    # Explicit offline mode before loading Diffusers/Transformers.
    os.environ["HF_HUB_OFFLINE"]="1"
    os.environ["TRANSFORMERS_OFFLINE"]="1"
    import torch
    from PIL import Image
    from diffusers import LTXImageToVideoPipeline
    from ai_input_snapshot import snapshot
    source,input_sha = snapshot(image)
    dtype = torch.bfloat16 if info.get("bf16") else torch.float16
    index=info['gpuIndex']
    if torch.cuda.get_device_name(index)!=info['gpuName']:
        raise RuntimeError('GPU selection changed before inference')
    evidence=DenoisingEvidence(index,steps)
    with torch.cuda.device(index):
        torch.cuda.reset_peak_memory_stats(index)
        pipe = LTXImageToVideoPipeline.from_pretrained(str(Path(root).resolve()), torch_dtype=dtype, local_files_only=True, use_safetensors=True)
        pipe.enable_model_cpu_offload(gpu_id=index)
        result = pipe(image=source,prompt=prompt,width=width,height=height,num_frames=frames,frame_rate=fps,num_inference_steps=steps,generator=torch.Generator(device="cpu").manual_seed(seed),output_type="pil",callback_on_step_end=evidence.callback,callback_on_step_end_tensor_inputs=["latents"]).frames[0]
        torch.cuda.synchronize(index)
        gpu_evidence=evidence.finish(int(torch.cuda.max_memory_allocated(index)),int(torch.cuda.max_memory_reserved(index)))
    motion=frame_evidence(result,width,height,frames)
    if verify_manifest_pin(manifest,manifest_sha)!=manifest_sha:
        raise RuntimeError('model manifest changed')
    verify_prepared(root,manifest)
    with tempfile.TemporaryDirectory(prefix='.opsis-ai-result-',dir=output.parent) as stage:
        draft=Path(stage)/'draft.webm';meta=Path(stage)/'draft.json'
        report=encode_draft(result,draft,width,height,fps)
        report.update({"pipeline":model["pipeline"],"modelRevision":model["sourceCommit"],"modelSource":model["source"],"modelManifestSHA256":manifest_sha,"inputSHA256":input_sha,"seed":seed,"inferenceSteps":steps,"resourceBudget":budget,"gpuBackend":info['gpuBackend'],"gpuIndex":index,"gpuName":info['gpuName']})
        report.update(gpu_evidence,motion,modelManifestExternallyPinned=expected_manifest_sha256 is not None,physicalGPUCertified=False,productionEligible=False)
        meta.write_text(json.dumps(report,indent=2),encoding='utf-8')
        publish_outputs(((meta,output.with_suffix('.json')),(draft,output)))
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    cap=sub.add_parser("capabilities");cap.add_argument("--cpu-only",action="store_true")
    v=sub.add_parser("verify");v.add_argument("--model",required=True,type=Path);v.add_argument("--manifest",required=True,type=Path)
    g=sub.add_parser("generate")
    for n in ("model","manifest","image","output"):g.add_argument("--"+n,required=True,type=Path)
    g.add_argument("--prompt",required=True);g.add_argument("--manifest-sha256")
    for n,val in (("width",704),("height",512),("frames",97),("fps",24),("steps",30),("seed",42)):g.add_argument("--"+n,type=int,default=val)
    for q in (cap,g):
        q.add_argument('--gpu-index',type=int);q.add_argument('--expected-gpu-name')
    a=p.parse_args()
    if a.command=="capabilities":r=capabilities(a.cpu_only,gpu_index=a.gpu_index,expected_gpu_name=a.expected_gpu_name)
    elif a.command=="verify":
        from model_manifest import verify_prepared
        doc=verify_prepared(a.model,a.manifest)
        r={"verified":True,"structuralChecksPassed":True,"modelRevision":doc["sourceCommit"],"inferenceCertified":False}
    else:r=generate(a.model,a.manifest,a.image,a.prompt,a.output,a.width,a.height,a.frames,a.fps,a.steps,a.seed,gpu_index=a.gpu_index,expected_gpu_name=a.expected_gpu_name,expected_manifest_sha256=a.manifest_sha256)
    print(json.dumps(r,indent=2))
