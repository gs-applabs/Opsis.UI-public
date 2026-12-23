"""Optional Cycles scene renderer; generated JSON scenes only, no untrusted .blend or scripts."""
import argparse,copy,hashlib,io,json,math,os,re,shutil,tempfile
from pathlib import Path,PurePosixPath
from PIL import Image
from offline_ai import digest
from safe_runner import bounded,require_new_paths,publish_outputs

TEXTURE_SLOTS={"base_color","roughness","normal"}
TEXTURE_LIMIT=64*1024**2
def validate_pbr(pbr,vertices):
    if not isinstance(pbr,dict) or set(pbr) not in ({"roughness","uv","textures"},{"roughness","uv","textures","tint"}):
        raise ValueError("invalid PBR material fields")
    if type(pbr["roughness"]) not in (int,float) or not .02<=pbr["roughness"]<=1:
        raise ValueError("invalid PBR roughness")
    if "tint" in pbr and (not isinstance(pbr["tint"],list) or len(pbr["tint"])!=3 or any(type(x) not in (int,float) or not 0<=x<=1 for x in pbr["tint"])):raise ValueError("invalid PBR tint")
    uv=pbr["uv"]
    if not isinstance(uv,list) or len(uv)!=len(vertices) or any(
        not isinstance(v,list) or len(v)!=2 or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>1000 for x in v) for v in uv):
        raise ValueError("PBR requires finite per-vertex UV coordinates")
    textures=pbr["textures"]
    if not isinstance(textures,dict) or not textures or set(textures)-TEXTURE_SLOTS or "base_color" not in textures:
        raise ValueError("PBR requires albedo and only supported texture slots")
    for item in textures.values():
        if not isinstance(item,dict) or set(item)!={"path","sha256","source","license"}:
            raise ValueError("invalid scanned texture metadata")
        path=item["path"]
        if not isinstance(path,str) or not re.fullmatch(r"[A-Za-z0-9._/-]+",path) or any(x in ("",".","..") for x in path.split("/")) or PurePosixPath(path).suffix.lower() not in (".png",".jpg",".jpeg"):
            raise ValueError("unsafe scanned texture path")
        if not isinstance(item["sha256"],str) or not re.fullmatch(r"[0-9a-f]{64}",item["sha256"]):
            raise ValueError("missing scanned texture digest")
        if item["license"]!="CC0-1.0" or not isinstance(item["source"],str) or not item["source"].startswith("https://") or len(item["source"])>2048:
            raise ValueError("scanned texture provenance must identify a CC0 source")
    return pbr

def stage_scanned_materials(doc,source_dir,stage):
    """Stage only bounded digest-pinned local image maps. No network or external scripts."""
    staged=copy.deepcopy(doc)
    source_dir=Path(source_dir).resolve()
    stage=Path(stage)
    total=0; cached={}
    for obj in staged["objects"]:
        if "pbr" not in obj:continue
        for item in obj["pbr"]["textures"].values():
            rel=PurePosixPath(item["path"])
            original=source_dir.joinpath(*rel.parts)
            if any(p.is_symlink() or (p.exists() and getattr(p.stat(),"st_file_attributes",0)&1024)
                   for p in (original,*original.parents) if p!=source_dir and p.is_relative_to(source_dir)):
                raise ValueError("unsafe texture link")
            resolved=original.resolve()
            if not resolved.is_relative_to(source_dir) or not resolved.is_file():
                raise ValueError("texture escapes scene directory or missing")
            key=(str(resolved),item["sha256"])
            if key not in cached:
                size=resolved.stat().st_size
                if not 0<size<=TEXTURE_LIMIT or total+size>256*1024**2:
                    raise ValueError("scanned texture byte budget")
                with resolved.open("rb") as f:raw=f.read(TEXTURE_LIMIT+1)
                if len(raw)!=size or hashlib.sha256(raw).hexdigest()!=item["sha256"]:
                    raise ValueError("scanned texture hash mismatch")
                with Image.open(io.BytesIO(raw)) as im:
                    expected="PNG" if rel.suffix.lower()==".png" else "JPEG"
                    if im.format!=expected or not 1<=im.width<=8192 or not 1<=im.height<=8192 or im.width*im.height>33554432:
                        raise ValueError("scanned texture dimensions or format invalid")
                    im.verify()
                name="textures/"+item["sha256"]+(".png" if expected=="PNG" else ".jpg")
                target=stage/name
                target.parent.mkdir(exist_ok=True)
                if not target.exists():
                    with target.open("xb") as f:f.write(raw)
                cached[key]=name;total+=size
            item["path"]=cached[key]
    if "vegetation" in staged:
        from vegetation_models import stage_models
        stage_models(staged["vegetation"],source_dir,stage)
    if "fauna" in staged:
        from fauna_models import stage_model
        stage_model(staged["fauna"],source_dir,stage)
    return staged

def validate_scene(doc):
    def vec(x,n,limit=1000):
        return isinstance(x,list) and len(x)==n and all(type(v) in (float,int) and math.isfinite(v) and abs(v)<=limit for v in x)
    if not isinstance(doc,dict) or set(doc) not in ({"camera","objects","lights"},{"camera","objects","lights","environment"},{"camera","objects","lights","environment","vegetation"},{"camera","objects","lights","environment","fauna"},{"camera","objects","lights","environment","vegetation","fauna"}):raise ValueError("invalid scene fields")
    if "environment" in doc:
        e=doc["environment"]
        if not isinstance(e,dict) or set(e) not in ({"color","strength","sunDirection","sunEnergy","sunColor"},{"color","strength","sunDirection","sunEnergy","sunColor","skyGradient"}) or not vec(e["color"],3,1) or min(e["color"])<0 or not vec(e["sunColor"],3,1) or min(e["sunColor"])<0 or not vec(e["sunDirection"],3,1) or sum(v*v for v in e["sunDirection"])<.01 or type(e["strength"]) not in (int,float) or not 0<=e["strength"]<=3 or type(e["sunEnergy"]) not in (int,float) or not 0<=e["sunEnergy"]<=10:
            raise ValueError("invalid environment lighting")
        if "skyGradient" in e and type(e["skyGradient"]) is not bool:raise ValueError("invalid sky gradient")
    if "vegetation" in doc:
        from vegetation_models import validate
        validate(doc["vegetation"])
    if "fauna" in doc:
        from fauna_models import validate
        validate(doc["fauna"])
    c=doc["camera"]
    if not isinstance(c,dict) or set(c)!={"position","target"} or not vec(c["position"],3) or not vec(c["target"],3) or c["position"]==c["target"]:raise ValueError("invalid camera")
    objs=doc["objects"];lights=doc["lights"]
    if not isinstance(objs,list) or not 1<=len(objs)<=32 or not isinstance(lights,list) or not 1<=len(lights)<=8:raise ValueError("scene budget")
    total=0
    for o in objs:
        if not isinstance(o,dict) or set(o) not in ({"vertices","faces","position","color","ior","glass"},{"vertices","faces","position","color","ior","glass","pbr"},{"vertices","faces","position","color","ior","glass","pbr","smooth"},{"vertices","faces","position","color","ior","glass","emission"}):raise ValueError("invalid mesh fields")
        if "smooth" in o and type(o["smooth"]) is not bool:raise ValueError("invalid smoothing flag")
        v,f=o["vertices"],o["faces"]
        if not isinstance(v,list) or not 3<=len(v)<=20000 or not all(vec(x,3) for x in v):raise ValueError("invalid mesh vertices")
        if not isinstance(f,list) or not 1<=len(f)<=40000 or any(not isinstance(x,list) or len(x)!=3 or len(set(x))!=3 or any(type(i) is not int or not 0<=i<len(v) for i in x) for x in f):raise ValueError("invalid mesh triangles")
        if "pbr" in o:
            if o["glass"] is not False:raise ValueError("scanned PBR and legacy glass are separate material modes")
            validate_pbr(o["pbr"],v)
        if "emission" in o:
            if o["glass"] is not False or type(o["emission"]) not in (float,int) or not 0<o["emission"]<=30:
                raise ValueError("invalid emissive mesh")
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
        stage=Path(tmp);job=stage/"scene.json";png=stage/"frame.png";evidence=stage/"device.json";job.write_text(json.dumps(stage_scanned_materials(doc,spec.parent,stage)),encoding="utf-8")
        cmd=[str(exe),"--background","--factory-startup","--disable-autoexec","--python-exit-code","1","--threads","2","--python",str(Path(__file__).with_name("cycles_worker.py").resolve()),"--",str(job),str(png),str(evidence),device,str(width),str(height),str(samples)]
        proc=bounded(cmd,stage,stage/"blender.log",timeout,cpu_only=device=="CPU")
        if proc.returncode or not png.is_file() or not evidence.is_file():raise RuntimeError("Cycles failed: "+proc.stdout[-1500:])
        info=json.loads(evidence.read_text(encoding="utf-8"))
        if info.get("device")!=device or info.get("engine")!="CYCLES" or info.get("glassObjects")!=sum(o["glass"] for o in doc["objects"]):raise ValueError("Cycles backend evidence mismatch")
        if info.get("scannedPBRObjects",0)!=sum("pbr" in o for o in doc["objects"]):raise ValueError("Cycles PBR evidence mismatch")
        if info.get("emissiveObjects",0)!=sum("emission" in o for o in doc["objects"]):raise ValueError("Cycles emission evidence mismatch")
        if "vegetation" in doc and info.get("vegetationInstances")!=sum(len(m["placements"]) for m in doc["vegetation"]):raise ValueError("vegetation evidence mismatch")
        if "fauna" in doc and (info.get("faunaInstances")!=1 or info.get("faunaBones",0)<8 or info.get("faunaClip")!=doc["fauna"]["clip"] or info.get("faunaCredit")!=doc["fauna"]["credit"]):raise ValueError("fauna evidence mismatch")
        if device=="HIP" and not info.get("selectedHIPDevices"):raise ValueError("HIP not selected")
        out=stage/"frame.webp"
        with Image.open(png) as im:
            if im.size!=(width,height):raise ValueError("unexpected rendered dimensions")
            rgb=im.convert("RGB")
            if rgb.getbbox() is None:raise ValueError("black render")
            rgb.save(out,"WEBP",lossless=True)
        report={"schema":1,"backend":"Blender Cycles","sceneSHA256":hashlib.sha256(raw).hexdigest(),"sha256":digest(out),"width":width,"height":height,"samples":samples,"deviceEvidence":info,"approved":False,"installerEligible":False,"manualVisualReviewRequired":True,"physicalGPUCertified":False}
        from scene_attribution import sources
        report["sourceAttribution"]=sources(doc)
        meta=stage/"frame.json";meta.write_text(json.dumps(report,indent=2),encoding="utf-8");publish_outputs(((out,output),(meta,side)))
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--scene",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--device",choices=["CPU","HIP"],default="CPU");p.add_argument("--width",type=int,default=1280);p.add_argument("--height",type=int,default=720);p.add_argument("--samples",type=int,default=32)
    a=p.parse_args();print(json.dumps(render(a.scene,a.output,device=a.device,width=a.width,height=a.height,samples=a.samples),indent=2))
