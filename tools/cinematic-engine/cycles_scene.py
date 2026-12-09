"""Optional Cycles scene renderer; generated JSON scenes only, no untrusted .blend or scripts."""
import argparse,json,math,os,shutil,tempfile
from pathlib import Path
from PIL import Image
from offline_ai import digest
from safe_runner import bounded,require_new_paths,publish_outputs

def validate_scene(doc):
    def vec(x,n,limit=1000):
        return isinstance(x,list) and len(x)==n and all(type(v) in (float,int) and math.isfinite(v) and abs(v)<=limit for v in x)
    if not isinstance(doc,dict) or set(doc)!={"camera","objects","lights"}:raise ValueError("invalid scene fields")
    c=doc["camera"]
    if not isinstance(c,dict) or set(c)!={"position","target"} or not vec(c["position"],3) or not vec(c["target"],3) or c["position"]==c["target"]:raise ValueError("invalid camera")
    objs=doc["objects"];lights=doc["lights"]
    if not isinstance(objs,list) or not 1<=len(objs)<=32 or not isinstance(lights,list) or not 1<=len(lights)<=8:raise ValueError("scene budget")
    total=0
    for o in objs:
        if not isinstance(o,dict) or set(o)!={"vertices","faces","position","color","ior","glass"}:raise ValueError("invalid mesh fields")
        v,f=o["vertices"],o["faces"]
        if not isinstance(v,list) or not 3<=len(v)<=20000 or not all(vec(x,3) for x in v):raise ValueError("invalid mesh vertices")
        if not isinstance(f,list) or not 1<=len(f)<=40000 or any(not isinstance(x,list) or len(x)!=3 or len(set(x))!=3 or any(type(i) is not int or not 0<=i<len(v) for i in x) for x in f):raise ValueError("invalid mesh triangles")
        total+=len(v)+len(f)
        if total>100000:raise ValueError("total mesh budget")
        if not vec(o["position"],3) or not vec(o["color"],3,1) or min(o["color"])<0 or type(o["glass"]) is not bool or type(o["ior"]) not in (int,float) or not 1<=o["ior"]<=2.5:raise ValueError("invalid material")
    for l in lights:
        if not isinstance(l,dict) or set(l)!={"position","power"} or not vec(l["position"],3) or type(l["power"]) not in (int,float) or not 0<l["power"]<=10000:raise ValueError("invalid light")
    return doc

def render(spec,output,executable=None,device="CPU",width=1280,height=720,samples=32,timeout=600):
    if device not in ("CPU","HIP") or (device!="CPU" and os.environ.get("OPSIS_CPU_ONLY")=="1"):raise ValueError("device unavailable in CPU-only mode")
    if type(width) is not int or type(height) is not int or not 32<=width<=3840 or not 32<=height<=2160 or type(samples) is not int or not 1<=samples<=128 or type(timeout) is not int or not 1<=timeout<=1800:raise ValueError("invalid render budget")
    output=Path(output)
    if output.is_symlink():raise FileExistsError("output symlink")
    output=output.resolve();side=output.with_suffix(".json")
    if output.suffix.lower()!=".webp":raise ValueError("output must be WebP")
    require_new_paths((output,side))
    spec=Path(spec)
    if spec.stat().st_size>8*1024**2:raise ValueError("scene file budget")
    raw=spec.read_bytes();doc=validate_scene(json.loads(raw))
    exe=executable or shutil.which("blender")
    if not exe:raise RuntimeError("Blender not installed; no render performed")
    exe=Path(exe).resolve()
    if not exe.is_file():raise ValueError("invalid Blender executable")
    output.parent.mkdir(parents=True,exist_ok=True)
    import hashlib
    with tempfile.TemporaryDirectory(prefix=".opsis-cycles-",dir=output.parent) as tmp:
        stage=Path(tmp);job=stage/"scene.json";png=stage/"frame.png";evidence=stage/"device.json";job.write_text(json.dumps(doc),encoding="utf-8")
        cmd=[str(exe),"--background","--factory-startup","--disable-autoexec","--python-exit-code","1","--threads","2","--python",str(Path(__file__).with_name("cycles_worker.py").resolve()),"--",str(job),str(png),str(evidence),device,str(width),str(height),str(samples)]
        proc=bounded(cmd,stage,stage/"blender.log",timeout,cpu_only=device=="CPU")
        if proc.returncode or not png.is_file() or not evidence.is_file():raise RuntimeError("Cycles failed: "+proc.stdout[-1500:])
        info=json.loads(evidence.read_text(encoding="utf-8"))
        if info.get("device")!=device or info.get("engine")!="CYCLES" or info.get("glassObjects")!=sum(o["glass"] for o in doc["objects"]):raise ValueError("Cycles backend evidence mismatch")
        if device=="HIP" and not info.get("selectedHIPDevices"):raise ValueError("HIP not selected")
        out=stage/"frame.webp"
        with Image.open(png) as im:
            if im.size!=(width,height):raise ValueError("unexpected rendered dimensions")
            rgb=im.convert("RGB")
            if rgb.getbbox() is None:raise ValueError("black render")
            rgb.save(out,"WEBP",lossless=True)
        report={"schema":1,"backend":"Blender Cycles","sceneSHA256":hashlib.sha256(raw).hexdigest(),"sha256":digest(out),"width":width,"height":height,"samples":samples,"deviceEvidence":info,"approved":False,"installerEligible":False,"manualVisualReviewRequired":True,"physicalGPUCertified":False}
        meta=stage/"frame.json";meta.write_text(json.dumps(report,indent=2),encoding="utf-8");publish_outputs(((out,output),(meta,side)))
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--scene",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--device",choices=["CPU","HIP"],default="CPU");p.add_argument("--width",type=int,default=1280);p.add_argument("--height",type=int,default=720);p.add_argument("--samples",type=int,default=32)
    a=p.parse_args();print(json.dumps(render(a.scene,a.output,device=a.device,width=a.width,height=a.height,samples=a.samples),indent=2))
