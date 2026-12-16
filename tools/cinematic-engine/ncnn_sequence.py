"""Offline bounded frame-sequence processing; AI frames are never native or approved."""
import argparse,json,math,shutil,tempfile,time
from pathlib import Path
from PIL import Image
from ncnn_backend import verify_bundle,_enhance,image_info,_guard
from offline_ai import digest
from safe_runner import bounded,require_new_paths,publish_outputs
from quality import cadence
from ai_input_snapshot import snapshot
from ncnn_chain_contract import sequence_profile, verify_manifest_pin, MAX_MEDIA_BYTES

def sequence_paths(folder):
    folder=Path(folder)
    if folder.is_symlink() or not folder.is_dir():raise ValueError("invalid input folder")
    paths=sorted(folder.iterdir())
    if not 2<=len(paths)<=3600:raise ValueError("expected 2..3600 input frames")
    if any(p.is_symlink() or not p.is_file() or p.name!=f"{i:08d}.png" for i,p in enumerate(paths)):raise ValueError("expected contiguous zero-based PNG sequence only")
    return paths

def process_sequence(kind,bundle,manifest,folder,output,fps,gpu,scale=2,end="hold",deadline=7200,*,upscale_bundle=None,upscale_manifest=None,upscale_gpu=None,manifest_sha256=None,upscale_manifest_sha256=None,require_full_profile=False):
    chain=upscale_bundle is not None
    if chain != (upscale_manifest is not None) or chain != (upscale_gpu is not None) or (not chain and upscale_manifest_sha256 is not None):raise ValueError("incomplete second-stage NCNN specification")
    if chain and kind!="rife":raise ValueError("two-stage pipeline starts with RIFE")
    if type(deadline) is not int or not 1<=deadline<=43200:raise ValueError("invalid job deadline")
    if end not in ("hold","loop") or (kind!="rife" and end!="hold"):raise ValueError("invalid endpoint mode")
    raw_output=Path(output)
    if raw_output.is_symlink():raise FileExistsError("output symlink")
    output=raw_output.resolve();side=output.with_suffix(".json")
    if output.suffix.lower()!=".webm":raise ValueError("output must be WebM")
    require_new_paths((output,side))
    paths=sequence_paths(folder);w,h=image_info(paths[0])
    if any(image_info(p)!=(w,h) for p in paths):raise ValueError("input dimensions invalid")
    roots=[Path(folder).resolve(),Path(bundle).resolve()]
    if chain:roots.append(Path(upscale_bundle).resolve())
    if any(output.is_relative_to(p) or side.is_relative_to(p) for p in roots):raise ValueError("output must be outside source and model bundles")
    ow,oh,count,outfps=sequence_profile(kind,w,h,len(paths),fps,scale,chain,end,require_full_profile)
    output.parent.mkdir(parents=True,exist_ok=True)
    # Reserve conservative uncompressed RGB staging budget plus 2 GiB.
    required=count*(ow*oh*3+oh*128+4096)+2*1024**3
    if shutil.disk_usage(output.parent).free<required:raise RuntimeError("insufficient staging disk space")
    _guard(kind,output.with_suffix(".webp"),gpu,min(deadline,180))
    bundle_sha=verify_manifest_pin(manifest,manifest_sha256,require_full_profile)
    verified=verify_bundle(bundle,manifest,kind)
    sr_verified=None;sr_sha=None
    if chain:
        _guard("realesrgan",output.with_suffix(".webp"),upscale_gpu,min(deadline,180))
        sr_sha=verify_manifest_pin(upscale_manifest,upscale_manifest_sha256,require_full_profile)
        sr_verified=verify_bundle(upscale_bundle,upscale_manifest,"realesrgan")
    input_shas=[digest(p) for p in paths];start=time.monotonic()
    if require_full_profile and kind=="rife" and snapshot(paths[0])[0].tobytes()==snapshot(paths[-1])[0].tobytes():
        raise ValueError("full loop source must not duplicate its endpoint")
    def remaining(limit):
        sec=math.floor(deadline-(time.monotonic()-start))
        if sec<1:raise TimeoutError("sequence deadline exceeded")
        return min(sec,limit)
    with tempfile.TemporaryDirectory(prefix=".opsis-sequence-",dir=output.parent) as tmp:
        stage=Path(tmp);frames=stage/"frames";frames.mkdir();work=stage/"work";work.mkdir()
        entries=[]
        def append(path,provenance,indices,expected_sha):
            idx=len(entries);dest=frames/f"{idx:08d}.png"
            image,actual=snapshot(path)
            if actual!=expected_sha:raise ValueError("frame changed before staging")
            stages=[provenance]
            if chain:
                sr=work/f"sr-{idx:08d}.webp"
                report=_enhance("realesrgan",sr_verified,upscale_manifest,path,sr,None,scale,upscale_gpu,remaining(180))
                if report["inputSHA256"]!=[expected_sha] or report["manifestSHA256"]!=sr_sha:raise ValueError("upscale stage provenance mismatch")
                image,actual=snapshot(sr)
                if actual!=report["outputSHA256"]:raise ValueError("upscale output changed")
                stages.append(report["frameProvenance"])
                sr.unlink();sr.with_suffix(".json").unlink()
            if image.size!=(ow,oh):raise ValueError("unexpected staged dimensions")
            image.save(dest)
            entries.append({"index":idx,"ptsSeconds":idx/outfps,"provenance":stages[-1],"stages":stages,"sourceIndices":indices,"sourceSHA256":[input_shas[i] for i in indices],"preEncodeSHA256":digest(dest)})
        def ai(i,j=None):
            dest=work/f"{i:08d}.webp"
            indices=[i] if j is None else [i,j]
            report=_enhance(kind,verified,manifest,paths[i],dest,paths[j] if j is not None else None,scale,gpu,remaining(180))
            if report["inputSHA256"]!=[input_shas[k] for k in indices] or report["manifestSHA256"]!=bundle_sha:raise ValueError("first stage provenance mismatch")
            append(dest,report["frameProvenance"],indices,report["outputSHA256"])
            dest.unlink();dest.with_suffix(".json").unlink()
        for i,path in enumerate(paths):
            remaining(7200)
            if kind=="realesrgan":ai(i)
            else:
                append(path,"source-frame",[i],input_shas[i])
                if i+1<len(paths):ai(i,i+1)
                elif end=="loop":ai(i,0)
                else:append(path,"endpoint-hold",[i],input_shas[i])
        if len(entries)!=count:raise RuntimeError("frame count mismatch")
        if [digest(p) for p in paths]!=input_shas or digest(manifest)!=bundle_sha:raise ValueError("inputs changed during processing")
        verify_bundle(bundle,manifest,kind)
        if chain:
            if digest(upscale_manifest)!=sr_sha:raise ValueError("upscale manifest changed")
            verify_bundle(upscale_bundle,upscale_manifest,"realesrgan")
        draft=stage/"draft.webm"
        def run(name,cmd,limit):
            result=bounded(cmd,stage,stage/(name+".log"),remaining(limit),cpu_only=True)
            if result.returncode:raise RuntimeError(name+" failed: "+result.stdout[-1000:])
            return result.stdout
        run("encode",["ffmpeg","-v","error","-n","-framerate",str(outfps),"-start_number","0","-i",str(frames/"%08d.png"),"-frames:v",str(count),"-an","-c:v","libvpx-vp9","-pix_fmt","yuv420p","-crf","23","-b:v","0","-threads","2","-fs",str(MAX_MEDIA_BYTES),str(draft)],3600)
        if not 0<draft.stat().st_size<MAX_MEDIA_BYTES:raise ValueError("media byte budget exceeded")
        data=json.loads(run("probe",["ffprobe","-v","error","-count_frames","-select_streams","v:0","-show_entries","stream=codec_name,width,height,r_frame_rate,nb_read_frames:format=duration","-of","json",str(draft)],600))
        s=data["streams"][0];duration=count/outfps
        if (s["codec_name"],s["width"],s["height"],s["r_frame_rate"],int(s["nb_read_frames"]))!=("vp9",ow,oh,f"{outfps}/1",count) or abs(float(data["format"]["duration"])-duration)>.02:raise ValueError("encoded stream mismatch")
        pts=json.loads(run("timestamps",["ffprobe","-v","error","-select_streams","v:0","-show_frames","-show_entries","frame=best_effort_timestamp_time","-of","json",str(draft)],600))
        timings=cadence([float(x["best_effort_timestamp_time"]) for x in pts["frames"]],outfps,count)
        run("decode",["ffmpeg","-v","error","-xerror","-threads","2","-i",str(draft),"-f","null","-"],600)
        report={"schema":1,"backend":kind,"model":verified[0]["model"],"bundleManifestSHA256":bundle_sha,"sourceSHA256":input_shas,"sourceFps":fps,"outputFps":outfps,"outputFrames":count,"durationSeconds":duration,"width":ow,"height":oh,"endpoint":end,"gpuId":gpu,"frameProvenance":entries,"cadence":timings,"sha256":digest(draft),"approved":False,"installerEligible":False,"manualVisualReviewRequired":True,"seamlessLoopCertified":False}
        report.update(pipeline=[kind]+(["realesrgan"] if chain else []),fullProfileRequested=require_full_profile,manifestPinned=manifest_sha256 is not None,upscaleModel=sr_verified[0]["model"] if chain else None,upscaleManifestSHA256=sr_sha,upscaleGpuId=upscale_gpu,productionEligible=False,physicalGPUCertified=False)
        meta=stage/"draft.json";meta.write_text(json.dumps(report,indent=2),encoding="utf-8")
        publish_outputs(((draft,output),(meta,side)))
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("kind",choices=["realesrgan","rife"])
    for k in ("bundle","manifest","frames","output"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--fps",type=int,required=True);p.add_argument("--gpu",type=int,required=True);p.add_argument("--scale",type=int,default=2);p.add_argument("--end",choices=["hold","loop"],default="hold")
    p.add_argument("--deadline",type=int,default=7200)
    p.add_argument("--manifest-sha256");p.add_argument("--upscale-bundle",type=Path);p.add_argument("--upscale-manifest",type=Path)
    p.add_argument("--upscale-manifest-sha256");p.add_argument("--upscale-gpu",type=int)
    p.add_argument("--require-full-profile",action="store_true")
    a=p.parse_args();print(json.dumps(process_sequence(a.kind,a.bundle,a.manifest,a.frames,a.output,a.fps,a.gpu,a.scale,a.end,a.deadline,upscale_bundle=a.upscale_bundle,upscale_manifest=a.upscale_manifest,upscale_gpu=a.upscale_gpu,manifest_sha256=a.manifest_sha256,upscale_manifest_sha256=a.upscale_manifest_sha256,require_full_profile=a.require_full_profile),indent=2))
