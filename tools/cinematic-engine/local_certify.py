"""Run local or notebook certification; outputs are diagnostics, never approved media."""
import argparse, datetime, json, os, platform, shutil, subprocess, sys
from pathlib import Path
from safe_runner import bounded, atomic_json
from resource_guard import available_ram,GIB
ROOT=Path(__file__).resolve().parent
LIMITS={'runtime':60,'unit-tests':600,'fox':180,'morph':180,'fhd':600,'4k':3600,'gpu-compute':60,'video-encoders':360,'ai-inference':3600,'approved-media':1800}

def run(args):
    out=args.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    cpu_only=args.mode in ("quick","full")
    report={"schema":2,"cpuOnly":cpu_only,"startedUTC":datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "mode":args.mode,"platform":platform.system(),"python":platform.python_version(),
            "sourceRevision":None,"checks":[],"nativePlaybackCertified":False,"nativeInstallerCertified":False}
    def save():
        atomic_json(out/"summary.json",report)
    def check(name,cmd,required=True):
        print("\n== "+name+" ==",flush=True)
        try:
            r=bounded(cmd,ROOT,out/(name+".log"),LIMITS.get(name,60),cpu_only=cpu_only)
            status="PASS" if r.returncode==0 else "FAIL"
            report["checks"].append({"name":name,"status":status,"exitCode":r.returncode,"required":required})
            print(status,flush=True);save();return r
        except subprocess.TimeoutExpired as e:
            report["checks"].append({"name":name,"status":"TIMEOUT","required":required,"seconds":e.timeout});save();print("TIMEOUT",flush=True);return None
        except KeyboardInterrupt:
            report["checks"].append({"name":name,"status":"CANCELLED","required":required});report["passed"]=False;save();raise
        except (OSError,RuntimeError) as e:
            report["checks"].append({"name":name,"status":"BLOCKED","required":required,"reason":str(e)})
            print("BLOCKED: "+str(e),flush=True);save();return None
    def blocked(name,why,required=True):
        report["checks"].append({"name":name,"status":"BLOCKED","required":required,"reason":why});save()
    needed=(4 if args.mode=="full" else 1)*1024**3
    if shutil.disk_usage(out).free<needed:
        blocked("disk-space","Insufficient free disk space for selected checks");report["passed"]=False;save();return 1
    report['availableRAMBytes']=available_ram()
    if args.mode in ('quick','full'):
        minimum=(4 if args.mode=='full' else 1)*GIB
        if report['availableRAMBytes'] is None or report['availableRAMBytes']<minimum:
            blocked('ram','Insufficient or unknown available RAM for selected checks');report['passed']=False;save();return 1
    # A GitHub source ZIP may be extracted inside an unrelated Git checkout.
    # Never attribute its diagnostics to that enclosing repository.
    report["sourceProvenance"]="unverified-source-archive"
    if shutil.which("git"):
        try:
            root=subprocess.run(["git","rev-parse","--show-toplevel"],cwd=ROOT,capture_output=True,text=True,timeout=10)
            if root.returncode==0 and Path(root.stdout.strip()).resolve()==ROOT.parent.parent:
                revision=subprocess.run(["git","rev-parse","HEAD"],cwd=ROOT,capture_output=True,text=True,timeout=10)
                if revision.returncode==0:
                    report["sourceRevision"]=revision.stdout.strip()
                    report["sourceProvenance"]="git-checkout"
        except (OSError,subprocess.TimeoutExpired):
            pass
    if platform.system()=="Windows" and shutil.which("powershell.exe"):
        check("display-adapters",["powershell.exe","-NoProfile","-Command","Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion | ConvertTo-Json -Compress"],False)
    if not cpu_only and shutil.which("amd-smi"):
        check("amd-driver",["amd-smi","static"],False)
    elif not cpu_only and shutil.which("rocm-smi"):
        check("amd-driver",["rocm-smi","--showproductname","--showmeminfo","vram"],False)
    if not cpu_only and shutil.which("nvidia-smi"):
        check("gpu-driver",["nvidia-smi","--query-gpu=name,memory.total,driver_version","--format=csv,noheader"],False)
    # NVIDIA-specific utility absence is normal on AMD systems.
    cap=check("runtime",[sys.executable,"offline_ai.py","capabilities"]+(["--cpu-only"] if cpu_only else []))
    runtime={}
    if cap and cap.returncode==0:
        try:runtime=json.loads(cap.stdout);report["runtime"]=runtime
        except ValueError:blocked("runtime-json","invalid capabilities output")
    if not cpu_only and runtime.get("gpuBackend") in ("cuda","rocm") and runtime.get("gpuAvailable"):
        check("gpu-compute",[sys.executable,"-c",'import torch; a=torch.arange(16,dtype=torch.float32,device="cuda"); b=(a*a).sum(); torch.cuda.synchronize(); assert b.item()==1240; print("GPU arithmetic verified (PyTorch CUDA/HIP API)")'])
    elif args.mode in ("gpu","probe"):blocked("gpu-compute","Compatible CUDA or ROCm PyTorch device not available")
    if args.mode in ("quick","full","probe"):
        check("video-encoders",[sys.executable,"encoder_probe.py","--vendor","cpu" if cpu_only else args.vendor,"--report",str(out/"encoder-report.json")])
    if args.mode in ("quick","full"):
        for exe in ("ffmpeg","ffprobe"):
            if not shutil.which(exe):blocked(exe,"Install FFmpeg and add it to PATH")
        # No discovery test is silently skipped: unittest logs are retained.
        r=check("unit-tests",[sys.executable,"-m","unittest","discover","-v","-p","test*.py"])
        if r and r.returncode==0:
            import re
            match=re.search(r"Ran (\d+) tests?",r.stdout)
            if not match or int(match.group(1))==0 or re.search(r"skipped=\d+",r.stdout):
                blocked("unit-test-completeness","No tests or skipped tests; inspect log")
        if not r or r.returncode!=0 or any(c["name"]=="unit-test-completeness" for c in report["checks"]):
            report["passed"]=False;save();return 1
        if not all(c['status']=='PASS' for c in report['checks'] if c['required']):
            report['passed']=False;save();return 1
        check("asset-registry",[sys.executable,"asset_registry.py"])
        check("fox",[sys.executable,"external_asset_check.py","--output",str(out/"fox")])
        check("morph",[sys.executable,"morph_external_check.py","--output",str(out/"morph")])
        check("fhd",[sys.executable,"smoke_r9.py","--duration","1","--output",str(out/"fhd")])
        if args.mode=="full" and all(c['status']=='PASS' for c in report['checks'] if c['required']):
            check("4k",[sys.executable,"smoke_r20.py","--width","3840","--height","2160","--duration","30","--output",str(out/"4k")])
    elif args.mode=="gpu":
        if not runtime.get("runtimeReady"):
            blocked("ai-inference","CUDA/ROCm PyTorch, optional AI packages or FFmpeg unavailable")
        elif not all((args.model,args.manifest)):
            blocked("ai-inference","Reviewed local model snapshot and manifest required")
        else:
            # Use generated geometric input only when no user input is supplied.
            if args.image:
                image=args.image.resolve()
            else:
                from PIL import Image,ImageDraw
                image=out/"input.webp"
                im=Image.new("RGB",(256,256),(24,38,70))
                ImageDraw.Draw(im).ellipse((64,64,192,192),fill=(230,170,70))
                im.save(image,lossless=True)
            r=check("ai-inference",[sys.executable,"offline_ai.py","generate","--model",str(args.model.resolve()),
              "--manifest",str(args.manifest.resolve()),"--image",str(image),"--prompt",
              "A stationary camera, gentle motion of the object, stable background",
              "--output",str(out/"ai-draft.webm"),"--width","256","--height","256","--frames","9","--fps","24","--steps","8"])
            if r and r.returncode==0:
                try:
                    d=json.loads((out/"ai-draft.json").read_text(encoding="utf-8"))
                    if d["decodedFrames"]!=9 or d["nativeFps"]!=24 or d["approved"] is not False:
                        raise ValueError("unexpected AI draft report")
                    report["aiInferenceCompleted"]=True
                except (OSError,ValueError,KeyError) as e:blocked("ai-report",str(e))
    if args.media:
        if not args.approval:blocked("approved-media","Approval file required")
        else:check("approved-media",[sys.executable,"release_gate.py","--queue",str(ROOT/"production-queue.json"),"--scene",args.scene,"--media",str(args.media.resolve()),"--approval",str(args.approval.resolve()),"--report",str(out/"admission.json")])
    report["aiInferenceCompleted"]=report.get("aiInferenceCompleted",False)
    report["finishedUTC"]=datetime.datetime.now(datetime.timezone.utc).isoformat()
    report["passed"]=all(c["status"]=="PASS" for c in report["checks"] if c["required"])
    save()
    print("\nSummary: "+str(out/"summary.json"))
    return 0 if report["passed"] else 1

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode",choices=("quick","full","gpu","probe"),default="quick")
    p.add_argument("--output",required=True,type=Path)
    for n in ("model","manifest","image","media","approval"):p.add_argument("--"+n,type=Path)
    p.add_argument("--scene",default="cinematic-14")
    p.add_argument("--vendor",choices=("amd","nvidia","intel","all"),default="amd")
    try:sys.exit(run(p.parse_args()))
    except KeyboardInterrupt:sys.exit(130)
