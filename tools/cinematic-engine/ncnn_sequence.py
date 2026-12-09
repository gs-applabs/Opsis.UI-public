"""Offline bounded frame-sequence processing; AI frames are never native or approved."""
import argparse,json,math,shutil,tempfile,time
from pathlib import Path
from PIL import Image
from ncnn_backend import verify_bundle,_enhance,image_info,_guard
from offline_ai import digest
from safe_runner import bounded,require_new_paths,publish_outputs
from quality import cadence

def sequence_paths(folder):
    folder=Path(folder)
    if folder.is_symlink() or not folder.is_dir():raise ValueError("invalid input folder")
    paths=sorted(folder.iterdir())
    if not 2<=len(paths)<=1800:raise ValueError("expected 2..1800 input frames")
    if any(p.is_symlink() or not p.is_file() or p.name!=f"{i:08d}.png" for i,p in enumerate(paths)):raise ValueError("expected contiguous zero-based PNG sequence only")
    return paths

def process_sequence(kind,bundle,manifest,folder,output,fps,gpu,scale=2,end="hold",deadline=7200):
    if kind not in ("rife","realesrgan") or type(fps) is not int or not 1<=fps<=60 or (kind=="rife" and fps>30):raise ValueError("invalid FPS or backend")
    if type(deadline) is not int or not 1<=deadline<=7200:raise ValueError("invalid job deadline")
    if end not in ("hold","loop") or (kind!="rife" and end!="hold"):raise ValueError("invalid endpoint mode")
    raw_output=Path(output)
    if raw_output.is_symlink():raise FileExistsError("output symlink")
    output=raw_output.resolve();side=output.with_suffix(".json")
    if output.suffix.lower()!=".webm":raise ValueError("output must be WebM")
    require_new_paths((output,side))
    paths=sequence_paths(folder);w,h=image_info(paths[0])
    if len(paths)/fps>30 or any(image_info(p)!=(w,h) for p in paths):raise ValueError("duration or input dimensions invalid")
    if output.is_relative_to(Path(folder).resolve()) or output.is_relative_to(Path(bundle).resolve()):raise ValueError("output must be outside source and bundle")
    if kind=="realesrgan" and (type(scale) is not int or scale not in (2,3,4)):raise ValueError("invalid scale")
    ow,oh=(w*scale,h*scale) if kind=="realesrgan" else (w,h)
    count=len(paths)*(2 if kind=="rife" else 1);outfps=fps*(2 if kind=="rife" else 1)
    if ow>3840 or oh>2160 or ow%2 or oh%2:raise ValueError("output dimensions must be even and within 4K")
    output.parent.mkdir(parents=True,exist_ok=True)
    # Reserve conservative uncompressed RGB staging budget plus 2 GiB.
    required=count*ow*oh*3+2*1024**3
    if shutil.disk_usage(output.parent).free<required:raise RuntimeError("insufficient staging disk space")
    _guard(kind,output.with_suffix(".webp"),gpu,min(deadline,180))
    verified=verify_bundle(bundle,manifest,kind);bundle_sha=digest(manifest)
    input_shas=[digest(p) for p in paths];start=time.monotonic()
    def remaining(limit):
        sec=math.floor(deadline-(time.monotonic()-start))
        if sec<1:raise TimeoutError("sequence deadline exceeded")
        return min(sec,limit)
    with tempfile.TemporaryDirectory(prefix=".opsis-sequence-",dir=output.parent) as tmp:
        stage=Path(tmp);frames=stage/"frames";frames.mkdir();work=stage/"work";work.mkdir()
        entries=[]
        def append(path,provenance,indices):
            idx=len(entries);dest=frames/f"{idx:08d}.png"
            with Image.open(path) as im:im.convert("RGB").save(dest)
            entries.append({"index":idx,"ptsSeconds":idx/outfps,"provenance":provenance,"sourceIndices":indices,"preEncodeSHA256":digest(dest)})
        def ai(i,j=None):
            dest=work/f"{i:08d}.webp"
            report=_enhance(kind,verified,manifest,paths[i],dest,paths[j] if j is not None else None,scale,gpu,remaining(180))
            append(dest,report["frameProvenance"],[i] if j is None else [i,j])
            dest.unlink();dest.with_suffix(".json").unlink()
        for i,path in enumerate(paths):
            remaining(7200)
            if kind=="realesrgan":ai(i)
            else:
                append(path,"source-frame",[i])
                if i+1<len(paths):ai(i,i+1)
                elif end=="loop":ai(i,0)
                else:append(path,"endpoint-hold",[i])
        if len(entries)!=count:raise RuntimeError("frame count mismatch")
        if [digest(p) for p in paths]!=input_shas or digest(manifest)!=bundle_sha:raise ValueError("inputs changed during processing")
        verify_bundle(bundle,manifest,kind)
        draft=stage/"draft.webm"
        def run(name,cmd,limit):
            result=bounded(cmd,stage,stage/(name+".log"),remaining(limit),cpu_only=True)
            if result.returncode:raise RuntimeError(name+" failed: "+result.stdout[-1000:])
            return result.stdout
        run("encode",["ffmpeg","-v","error","-n","-framerate",str(outfps),"-start_number","0","-i",str(frames/"%08d.png"),"-frames:v",str(count),"-an","-c:v","libvpx-vp9","-pix_fmt","yuv420p","-crf","23","-b:v","0","-threads","2",str(draft)],1800)
        data=json.loads(run("probe",["ffprobe","-v","error","-count_frames","-select_streams","v:0","-show_entries","stream=codec_name,width,height,r_frame_rate,nb_read_frames:format=duration","-of","json",str(draft)],600))
        s=data["streams"][0];duration=count/outfps
        if (s["codec_name"],s["width"],s["height"],s["r_frame_rate"],int(s["nb_read_frames"]))!=("vp9",ow,oh,f"{outfps}/1",count) or abs(float(data["format"]["duration"])-duration)>.02:raise ValueError("encoded stream mismatch")
        pts=json.loads(run("timestamps",["ffprobe","-v","error","-select_streams","v:0","-show_frames","-show_entries","frame=best_effort_timestamp_time","-of","json",str(draft)],600))
        timings=cadence([float(x["best_effort_timestamp_time"]) for x in pts["frames"]],outfps,count)
        run("decode",["ffmpeg","-v","error","-xerror","-threads","2","-i",str(draft),"-f","null","-"],600)
        report={"schema":1,"backend":kind,"model":verified[0]["model"],"bundleManifestSHA256":bundle_sha,"sourceSHA256":input_shas,"sourceFps":fps,"outputFps":outfps,"outputFrames":count,"durationSeconds":duration,"width":ow,"height":oh,"endpoint":end,"gpuId":gpu,"frameProvenance":entries,"cadence":timings,"sha256":digest(draft),"approved":False,"installerEligible":False,"manualVisualReviewRequired":True,"seamlessLoopCertified":False}
        meta=stage/"draft.json";meta.write_text(json.dumps(report,indent=2),encoding="utf-8")
        publish_outputs(((draft,output),(meta,side)))
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("kind",choices=["realesrgan","rife"])
    for k in ("bundle","manifest","frames","output"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--fps",type=int,required=True);p.add_argument("--gpu",type=int,required=True);p.add_argument("--scale",type=int,default=2);p.add_argument("--end",choices=["hold","loop"],default="hold")
    a=p.parse_args();print(json.dumps(process_sequence(a.kind,a.bundle,a.manifest,a.frames,a.output,a.fps,a.gpu,a.scale,a.end),indent=2))
