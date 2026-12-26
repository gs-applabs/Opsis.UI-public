"""Bounded Cycles animation to validated WebM; no external scene scripts."""
import argparse,hashlib,json,math,os,shutil,tempfile,time
from pathlib import Path
from PIL import Image
from cycles_scene import validate_scene,stage_scanned_materials
from offline_ai import digest
from quality import cadence
from safe_runner import bounded,require_new_paths,publish_outputs

def validate_animation(doc):
    if not isinstance(doc,dict) or set(doc)!={"scene","frames","fps","tracks"}:raise ValueError("invalid animation fields")
    validate_scene(doc["scene"])
    n,fps=doc["frames"],doc["fps"]
    if type(n) is not int or type(fps) is not int or not 2<=n<=1800 or not 1<=fps<=60 or n/fps>30:raise ValueError("animation frame budget")
    tracks=doc["tracks"]
    if not isinstance(tracks,list) or not (0 if "fauna" in doc["scene"] else 1)<=len(tracks)<=len(doc["scene"]["objects"]):raise ValueError("invalid tracks")
    seen=set()
    for t in tracks:
        if not isinstance(t,dict) or set(t) not in ({"object","cycles","translation","rotationAxes"},{"object","cycles","translation","rotationAxes","surfaceWave"},{"object","cycles","translation","rotationAxes","orbit"}):raise ValueError("invalid track")
        i=t["object"]
        if type(i) is not int or i in seen or not 0<=i<len(doc["scene"]["objects"]):raise ValueError("invalid track index")
        seen.add(i)
        if type(t["cycles"]) is not int or not 1<=t["cycles"]<=20:raise ValueError("invalid cycles")
        if "surfaceWave" in t:
            w=t["surfaceWave"];o=doc["scene"]["objects"][i]
            if not isinstance(w,dict) or set(w) not in ({"amplitude","wavelength","direction"},{"amplitude","wavelength","direction","weights"}) or type(w["amplitude"]) not in (int,float) or not 0<w["amplitude"]<=.12 or type(w["wavelength"]) not in (int,float) or not .1<=w["wavelength"]<=20 or not isinstance(w["direction"],list) or len(w["direction"])!=2 or any(type(x) not in (float,int) or not math.isfinite(x) or abs(x)>1 for x in w["direction"]) or sum(x*x for x in w["direction"])<.01:
                raise ValueError("invalid surface wave")
            if "weights" in w and (not isinstance(w["weights"],list) or len(w["weights"])!=len(o["vertices"]) or any(type(x) not in (int,float) or not 0<=x<=1 for x in w["weights"])):raise ValueError("invalid surface weights")
            if not o["glass"] or any(t["translation"]) or any(t["rotationAxes"]):
                raise ValueError("surface wave requires stationary dielectric mesh")
        if "orbit" in t:
            orbit=t["orbit"]
            if "emission" not in doc["scene"]["objects"][i] or not isinstance(orbit,dict) or set(orbit)!={"radius","phase"} or not isinstance(orbit["radius"],list) or len(orbit["radius"])!=3 or any(type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=2 for x in orbit["radius"]) or type(orbit["phase"]) not in (int,float) or not math.isfinite(orbit["phase"]) or abs(orbit["phase"])>2*math.pi:
                raise ValueError("invalid emissive particle orbit")
        a=t["translation"];b=t["rotationAxes"]
        if not isinstance(a,list) or len(a)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>100 for x in a):raise ValueError("invalid translation")
        if not isinstance(b,list) or len(b)!=3 or any(type(x) is not int or abs(x)>1 for x in b):raise ValueError("invalid rotation")
    return doc

def render_animation(spec,output,executable=None,device="CPU",width=1280,height=720,samples=16,deadline=7200):
    if device not in ("CPU","HIP") or (device=="HIP" and os.environ.get("OPSIS_CPU_ONLY")=="1"):raise ValueError("invalid device in CPU-only mode")
    if any(type(x) is not int for x in (width,height,samples,deadline)) or not 32<=width<=3840 or not 32<=height<=2160 or width%2 or height%2 or not 1<=samples<=128 or not 1<=deadline<=7200:raise ValueError("invalid render budget")
    output=Path(output)
    if output.is_symlink():raise FileExistsError("output symlink")
    output=output.resolve();side=output.with_suffix(".json")
    if output.suffix.lower()!=".webm":raise ValueError("output must be WebM")
    require_new_paths((output,side))
    spec=Path(spec)
    if spec.stat().st_size>8*1024**2:raise ValueError("scene file budget")
    raw=spec.read_bytes();doc=validate_animation(json.loads(raw));n,fps=doc["frames"],doc["fps"]
    exe=executable or shutil.which("blender")
    if not exe:raise RuntimeError("Blender not installed")
    exe=Path(exe).resolve()
    if not exe.is_file():raise ValueError("invalid Blender executable")
    output.parent.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(output.parent).free<n*width*height*4+2*1024**3:raise RuntimeError("insufficient staging disk")
    started=time.monotonic()
    with tempfile.TemporaryDirectory(prefix=".opsis-cycles-animation-",dir=output.parent) as tmp:
        stage=Path(tmp);frames=stage/"frames";frames.mkdir();job=stage/"scene.json";info=stage/"device.json";draft=stage/"draft.webm"
        job.write_text(json.dumps({**stage_scanned_materials(doc["scene"],spec.parent,stage),"animation":{k:doc[k] for k in ("frames","fps","tracks")}}),encoding="utf-8")
        def run(name,cmd,cap,cpu=True):
            left=math.floor(deadline-(time.monotonic()-started))
            if left<1:raise TimeoutError("animation deadline")
            res=bounded(cmd,stage,stage/(name+".log"),min(left,cap),cpu_only=cpu)
            if res.returncode:raise RuntimeError(name+" failed: "+res.stdout[-2500:])
            return res.stdout
        run("render",[str(exe),"--background","--factory-startup","--disable-autoexec","--python-exit-code","1","--threads","2","--python",str(Path(__file__).with_name("cycles_worker.py").resolve()),"--",str(job),str(frames),str(info),device,str(width),str(height),str(samples)],7200,device=="CPU")
        evidence=json.loads(info.read_text(encoding="utf-8"))
        if evidence.get("engine")!="CYCLES" or evidence.get("device")!=device or evidence.get("renderedFrames")!=n or (device=="HIP" and not evidence.get("selectedHIPDevices")):raise ValueError("render evidence mismatch")
        if evidence.get("scannedPBRObjects",0)!=sum("pbr" in o for o in doc["scene"]["objects"]):raise ValueError("Cycles PBR evidence mismatch")
        if evidence.get("emissiveObjects",0)!=sum("emission" in o for o in doc["scene"]["objects"]):raise ValueError("Cycles emission evidence mismatch")
        if "vegetation" in doc["scene"] and evidence.get("vegetationInstances")!=sum(len(m["placements"]) for m in doc["scene"]["vegetation"]):raise ValueError("vegetation evidence mismatch")
        if ("vegetation" in doc["scene"] or any("weights" in t.get("surfaceWave",{}) for t in doc["tracks"])) and evidence.get("staticIntegrityVerified") is not True:raise ValueError("missing static integrity evidence")
        if any(m.get("wind",0)>0 for m in doc["scene"].get("vegetation",[])) and (evidence.get("rootedWindMeshes",0)<1 or evidence.get("fixedRootVertices",0)<1):raise ValueError("missing rooted wind evidence")
        if any(m.get("wind",0)>0 and m["asset"]=="pine_sapling_small" for m in doc["scene"].get("vegetation",[])) and evidence.get("fixedWoodVertices",0)<1:raise ValueError("missing static bark mask evidence")
        if "fauna" in doc["scene"] and (evidence.get("faunaInstances")!=1 or evidence.get("faunaBones",0)<8 or evidence.get("faunaClip")!=doc["scene"]["fauna"]["clip"] or evidence.get("faunaDistinctPoses",0)<2 or evidence.get("faunaCredit")!=doc["scene"]["fauna"]["credit"] or evidence.get("staticIntegrityVerified") is not True):raise ValueError("missing skeletal flight evidence")
        paths=sorted(frames.iterdir())
        if len(paths)!=n or any(x.name!=f"{i:08d}.png" or x.is_symlink() for i,x in enumerate(paths)):raise ValueError("render frame inventory mismatch")
        hashes=[]
        for path in paths:
            with Image.open(path) as im:
                if im.size!=(width,height) or im.convert("RGB").getbbox() is None:raise ValueError("invalid render frame")
                im.load()
            hashes.append(digest(path))
        run("encode",["ffmpeg","-v","error","-n","-framerate",str(fps),"-start_number","0","-i",str(frames/"%08d.png"),"-frames:v",str(n),"-an","-c:v","libvpx-vp9","-pix_fmt","yuv420p","-crf","23","-b:v","0","-threads","2",str(draft)],1800)
        data=json.loads(run("probe",["ffprobe","-v","error","-count_frames","-select_streams","v:0","-show_entries","stream=codec_name,width,height,r_frame_rate,nb_read_frames:format=duration","-of","json",str(draft)],600))
        s=data["streams"][0]
        if (s["codec_name"],s["width"],s["height"],s["r_frame_rate"],int(s["nb_read_frames"]))!=("vp9",width,height,f"{fps}/1",n) or abs(float(data["format"]["duration"])-n/fps)>.02:raise ValueError("stream mismatch")
        pts=json.loads(run("timestamps",["ffprobe","-v","error","-select_streams","v:0","-show_frames","-show_entries","frame=best_effort_timestamp_time","-of","json",str(draft)],600))
        timing=cadence([float(x["best_effort_timestamp_time"]) for x in pts["frames"]],fps,n)
        run("decode",["ffmpeg","-v","error","-xerror","-threads","2","-i",str(draft),"-f","null","-"],600)
        report={"schema":1,"backend":"Blender Cycles","deviceEvidence":evidence,"sceneSHA256":hashlib.sha256(raw).hexdigest(),"sha256":digest(draft),"width":width,"height":height,"nativeFps":fps,"decodedFrames":n,"durationSeconds":n/fps,"cadence":timing,"nativeFrameSHA256":hashes,"interpolated":False,"approved":False,"installerEligible":False,"manualVisualReviewRequired":True,"seamlessLoopCertified":False,"physicalGPUCertified":False}
        from scene_attribution import sources
        report["sourceAttribution"]=sources(doc["scene"])
        meta=stage/"draft.json";meta.write_text(json.dumps(report,indent=2),encoding="utf-8")
        publish_outputs(((draft,output),(meta,side)))
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--scene",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--device",choices=["CPU","HIP"],default="CPU");p.add_argument("--width",type=int,default=1280);p.add_argument("--height",type=int,default=720);p.add_argument("--samples",type=int,default=16)
    a=p.parse_args();print(json.dumps(render_animation(a.scene,a.output,device=a.device,width=a.width,height=a.height,samples=a.samples),indent=2))
