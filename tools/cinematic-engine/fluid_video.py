"""Bake Mantaflow and render its actual domain using Cycles in a single isolated process."""
import argparse,hashlib,json,math,shutil,tempfile,time
from pathlib import Path
from PIL import Image,ImageChops
from mantaflow_backend import validate_fluid
from liquid_flow_contract import verify_liquid_flow_evidence
from liquid_surface_audit import verify_surface_audit
from offline_ai import digest
from quality import cadence
from safe_runner import bounded,require_new_paths,publish_outputs

def render_fluid(spec,output,executable=None,width=1280,height=720,samples=16,deadline=1800,gas_backend="cycles",vdb_python=None):
    if any(type(x) is not int for x in (width,height,samples,deadline)) or not 32<=width<=3840 or not 32<=height<=2160 or width%2 or height%2 or not 1<=samples<=128 or not 1<=deadline<=7200:raise ValueError("invalid render budget")
    output=Path(output)
    if output.is_symlink():raise FileExistsError("output symlink")
    output=output.resolve();side=output.with_suffix(".json")
    if output.suffix.lower()!=".webm":raise ValueError("output must be WebM")
    require_new_paths((output,side))
    spec=Path(spec)
    if spec.stat().st_size>100000:raise ValueError("spec budget")
    raw=spec.read_bytes();doc=validate_fluid(json.loads(raw));n=doc["frames"];fps=24
    if gas_backend not in ("cycles","openvdb-cpu") or (gas_backend=="openvdb-cpu" and doc["kind"]=="liquid"):raise ValueError("invalid gas backend")
    if gas_backend=="openvdb-cpu":
        if vdb_python is None:raise ValueError("explicit OpenVDB Python executable required")
        vdb_python=Path(vdb_python).resolve()
        if not vdb_python.is_file():raise ValueError("missing OpenVDB Python executable")
    exe=executable or shutil.which("blender")
    if not exe:raise RuntimeError("Blender not installed")
    exe=Path(exe).resolve()
    if not exe.is_file():raise ValueError("invalid Blender executable")
    output.parent.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(output.parent).free<n*width*height*4+3*1024**3:raise RuntimeError("insufficient staging disk")
    started=time.monotonic()
    with tempfile.TemporaryDirectory(prefix=".opsis-fluid-video-",dir=output.parent) as tmp:
        stage=Path(tmp);frames=stage/"frames";frames.mkdir();cache=stage/"cache";cache.mkdir();job=stage/"fluid.json";info=stage/"evidence.json";draft=stage/"draft.webm"
        job.write_text(json.dumps(doc),encoding="utf-8")
        def run(name,cmd,cap):
            left=math.floor(deadline-(time.monotonic()-started))
            if left<1:raise TimeoutError("fluid render deadline")
            res=bounded(cmd,stage,stage/(name+".log"),min(left,cap),cpu_only=True)
            if res.returncode:raise RuntimeError(name+" failed: "+res.stdout[-3000:])
            return res.stdout
        command=[str(exe),"--background","--factory-startup","--disable-autoexec","--python-exit-code","1","--threads","2","--python",str(Path(__file__).with_name("mantaflow_worker.py").resolve()),"--",str(job),str(cache),str(info)]
        if gas_backend=="cycles":
            run("bake-render",command+[str(frames),str(width),str(height),str(samples)],7200)
            evidence=json.loads(info.read_text(encoding="utf-8"));engine="CYCLES"
        else:
            run("bake",command,1800)
            evidence=json.loads(info.read_text(encoding="utf-8"));render_info=stage/"vdb-render.json"
            run("vdb-render",[str(vdb_python),str(Path(__file__).with_name("vdb_render_worker.py").resolve()),str(job),str(cache),str(frames),str(render_info),str(width),str(height)],1800)
            evidence.update(json.loads(render_info.read_text(encoding="utf-8")));engine="OpenVDB orthographic CPU"
        if evidence.get("kind")!=doc["kind"] or evidence.get("frames")!=n or evidence.get("resolution")!=doc["resolution"] or evidence.get("bakeFinished") is not True or evidence.get("renderedFrames")!=n or evidence.get("renderEngine")!=engine or evidence.get("renderDevice")!="CPU":raise ValueError("fluid render evidence mismatch")
        verify_liquid_flow_evidence(doc,evidence)
        verify_surface_audit(doc,evidence)
        inventory=sorted(cache.rglob("*"))
        if any(x.is_symlink() for x in inventory):raise ValueError("unsafe fluid cache")
        data=[x for x in inventory if x.is_file() and x.relative_to(cache).parts[0]=="data" and x.stat().st_size>0]
        if len(data)<n:raise ValueError("incomplete fluid cache")
        if doc["kind"]=="liquid":
            mesh=[x for x in inventory if x.is_file() and x.relative_to(cache).parts[0]=="mesh" and x.stat().st_size>0]
            if len(mesh)<n:raise ValueError("incomplete liquid mesh")
        paths=sorted(frames.iterdir())
        if len(paths)!=n or any(x.name!=f"{i:08d}.png" or not x.is_file() or x.is_symlink() for i,x in enumerate(paths)):raise ValueError("render frame inventory mismatch")
        hashes=[];small_first=None;changes=0
        for path in paths:
            with Image.open(path) as im:
                if im.size!=(width,height) or im.convert("RGB").getbbox() is None:raise ValueError("invalid frame")
                small=im.convert("RGB").resize((64,64))
                if small_first is None:small_first=small
                elif ImageChops.difference(small_first,small).getbbox():changes+=1
            hashes.append(digest(path))
        if not changes:raise ValueError("all rendered frames identical; fluid evidence: "+json.dumps(evidence.get("fluidSamples",[]))[-3500:])
        run("encode",["ffmpeg","-v","error","-n","-framerate",str(fps),"-start_number","0","-i",str(frames/"%08d.png"),"-frames:v",str(n),"-an","-c:v","libvpx-vp9","-pix_fmt","yuv420p","-crf","23","-b:v","0","-threads","2",str(draft)],1800)
        meta=json.loads(run("probe",["ffprobe","-v","error","-count_frames","-select_streams","v:0","-show_entries","stream=codec_name,width,height,r_frame_rate,nb_read_frames:format=duration","-of","json",str(draft)],600))
        s=meta["streams"][0]
        if (s["codec_name"],s["width"],s["height"],s["r_frame_rate"],int(s["nb_read_frames"]))!=("vp9",width,height,"24/1",n) or abs(float(meta["format"]["duration"])-n/fps)>.02:raise ValueError("stream mismatch")
        pts=json.loads(run("timestamps",["ffprobe","-v","error","-select_streams","v:0","-show_frames","-show_entries","frame=best_effort_timestamp_time","-of","json",str(draft)],600))
        timing=cadence([float(x["best_effort_timestamp_time"]) for x in pts["frames"]],fps,n)
        run("decode",["ffmpeg","-v","error","-xerror","-threads","2","-i",str(draft),"-f","null","-"],600)
        report={"schema":1,"backend":"Mantaflow+Cycles" if gas_backend=="cycles" else "Mantaflow+OpenVDB CPU","specSHA256":hashlib.sha256(raw).hexdigest(),"sha256":digest(draft),"width":width,"height":height,"nativeFps":fps,"decodedFrames":n,"durationSeconds":n/fps,"cadence":timing,"nativeFrameSHA256":hashes,"changedFrames":changes,"cacheFiles":len(data),"simulationEvidence":evidence,"approved":False,"installerEligible":False,"physicalValidation":False,"manualVisualReviewRequired":True,"seamlessLoopCertified":False,"interpolated":False}
        reportfile=stage/"draft.json";reportfile.write_text(json.dumps(report,indent=2),encoding="utf-8")
        publish_outputs(((draft,output),(reportfile,side)))
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--spec",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--width",type=int,default=1280);p.add_argument("--height",type=int,default=720);p.add_argument("--samples",type=int,default=16)
    p.add_argument("--gas-backend",choices=["cycles","openvdb-cpu"],default="cycles");p.add_argument("--vdb-python",type=Path)
    a=p.parse_args();print(json.dumps(render_fluid(a.spec,a.output,width=a.width,height=a.height,samples=a.samples,gas_backend=a.gas_backend,vdb_python=a.vdb_python),indent=2))
