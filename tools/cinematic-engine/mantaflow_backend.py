"""Optional Mantaflow finite simulation/cache diagnostic, with no external .blend inputs."""
import argparse,hashlib,json,math,shutil,tempfile,zipfile
from pathlib import Path
from safe_runner import bounded,require_new_paths,publish_outputs
from offline_ai import digest
from liquid_flow_contract import validate_box,validate_liquid_flow,verify_liquid_flow_evidence
from liquid_surface_audit import verify_surface_audit

def validate_fluid(doc):
    required={"kind","frames","resolution","source","obstacle"}
    if not isinstance(doc,dict) or not required<=set(doc)<=required|{"liquid_flow","surface_audit"}:raise ValueError("invalid fluid fields")
    if doc["kind"] not in ("liquid","smoke","fire"):raise ValueError("invalid fluid kind")
    if type(doc["frames"]) is not int or not 4<=doc["frames"]<=120 or type(doc["resolution"]) is not int or not 16<=doc["resolution"]<=64:raise ValueError("fluid budget")
    if doc["frames"]*doc["resolution"]**3>16000000:raise ValueError("fluid voxel budget")
    if "surface_audit" in doc and (type(doc["surface_audit"]) is not bool or (doc["surface_audit"] and doc["kind"]!="liquid")):raise ValueError("invalid liquid surface audit option")
    validate_box(doc["source"])
    if doc["obstacle"] is not None:validate_box(doc["obstacle"])
    validate_liquid_flow(doc)
    return doc

def bake(spec,output,executable=None,timeout=900):
    if type(timeout) is not int or not 1<=timeout<=1800:raise ValueError("invalid timeout")
    output=Path(output)
    if output.is_symlink():raise FileExistsError("output symlink")
    output=output.resolve();side=output.with_suffix(".json")
    if output.suffix.lower()!=".zip":raise ValueError("output must be ZIP")
    require_new_paths((output,side))
    spec=Path(spec)
    if spec.stat().st_size>100000:raise ValueError("spec budget")
    raw=spec.read_bytes();doc=validate_fluid(json.loads(raw))
    exe=executable or shutil.which("blender")
    if not exe:raise RuntimeError("Blender not installed")
    exe=Path(exe).resolve()
    if not exe.is_file():raise ValueError("invalid Blender executable")
    output.parent.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(output.parent).free<2*1024**3:raise RuntimeError("insufficient cache disk")
    with tempfile.TemporaryDirectory(prefix=".opsis-manta-",dir=output.parent) as tmp:
        stage=Path(tmp);job=stage/"fluid.json";cache=stage/"cache";cache.mkdir();reportfile=stage/"evidence.json"
        job.write_text(json.dumps(doc),encoding="utf-8")
        cmd=[str(exe),"--background","--factory-startup","--disable-autoexec","--python-exit-code","1","--threads","2","--python",str(Path(__file__).with_name("mantaflow_worker.py").resolve()),"--",str(job),str(cache),str(reportfile)]
        result=bounded(cmd,stage,stage/"bake.log",timeout,cpu_only=True)
        if result.returncode or not reportfile.is_file():raise RuntimeError("Mantaflow failed: "+result.stdout[-3000:])
        info=json.loads(reportfile.read_text(encoding="utf-8"))
        if info.get("kind")!=doc["kind"] or info.get("frames")!=doc["frames"] or info.get("resolution")!=doc["resolution"] or info.get("bakeFinished") is not True:raise ValueError("fluid evidence mismatch")
        verify_liquid_flow_evidence(doc,info)
        verify_surface_audit(doc,info)
        paths=sorted(x for x in cache.rglob("*") if x.is_file())
        if not paths or any(x.is_symlink() for x in cache.rglob("*")):raise ValueError("missing or unsafe cache")
        data=[x for x in paths if x.relative_to(cache).parts[0]=="data" and x.stat().st_size>0]
        if len(data)<doc["frames"]:raise ValueError("incomplete fluid data cache")
        total=sum(x.stat().st_size for x in paths)
        if total>512*1024**2:raise ValueError("cache exceeds archive budget")
        if doc["kind"]=="liquid":
            mesh=[x for x in paths if x.relative_to(cache).parts[0]=="mesh" and x.stat().st_size>0]
            if len(mesh)<doc["frames"]:raise ValueError("incomplete liquid mesh cache")
        inventory={x.relative_to(cache).as_posix():digest(x) for x in paths}
        archive=stage/"draft.zip"
        with zipfile.ZipFile(archive,"x",compression=zipfile.ZIP_DEFLATED) as z:
            for x in paths:z.write(x,"cache/"+x.relative_to(cache).as_posix())
            z.writestr("spec.json",json.dumps(doc,indent=2));z.writestr("evidence.json",json.dumps(info,indent=2))
        with zipfile.ZipFile(archive) as z:
            if z.testzip() is not None:raise ValueError("cache ZIP failed")
        report={"schema":1,"backend":"Blender Mantaflow","specSHA256":hashlib.sha256(raw).hexdigest(),"sha256":digest(archive),"cacheFiles":inventory,"cacheBytes":total,"simulationEvidence":info,"approved":False,"installerEligible":False,"physicalValidation":False,"visualReviewRequired":True}
        meta=stage/"draft.json";meta.write_text(json.dumps(report,indent=2),encoding="utf-8");publish_outputs(((archive,output),(meta,side)))
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--spec",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();print(json.dumps(bake(a.spec,a.output),indent=2))
