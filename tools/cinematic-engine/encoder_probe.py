"""Independent hardware encoder smoke: advertised does not mean usable."""
import argparse, json, shutil, subprocess, tempfile
from pathlib import Path

ENCODERS={"libvpx-vp9":"vp9","h264_amf":"h264","hevc_amf":"hevc","av1_amf":"av1",
          "h264_nvenc":"h264","hevc_nvenc":"hevc","av1_nvenc":"av1",
          "h264_qsv":"h264","hevc_qsv":"hevc","av1_qsv":"av1"}

def advertised(text):
    result=set()
    for line in text.splitlines():
        bits=line.split()
        if len(bits)>=2 and len(bits[0])==6 and bits[0][0]=="V" and bits[1] in ENCODERS:
            result.add(bits[1])
    return result

def invoke(args,timeout=60):
    return subprocess.run(args,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=timeout)

def probe_one(encoder,folder):
    codec=ENCODERS[encoder]
    path=Path(folder)/(encoder+(".webm" if codec=="vp9" else ".mkv"))
    result={"encoder":encoder,"codec":codec,"status":"FAIL","productionEligible":False}
    try:
        r=invoke(["ffmpeg","-v","error","-nostdin","-n","-f","lavfi","-i",
                  "testsrc2=size=128x128:rate=24:duration=1","-an","-c:v",encoder,
                  "-pix_fmt","yuv420p",str(path)])
        if r.returncode:raise RuntimeError(r.stderr[-1500:])
        r=invoke(["ffprobe","-v","error","-count_frames","-select_streams","v:0","-show_entries",
                  "stream=codec_name,width,height,nb_read_frames","-of","json",str(path)])
        if r.returncode:raise RuntimeError(r.stderr[-1500:])
        s=json.loads(r.stdout)["streams"][0]
        if (s["codec_name"],s["width"],s["height"],int(s["nb_read_frames"]))!=(codec,128,128,24):
            raise ValueError("unexpected stream profile")
        r=invoke(["ffmpeg","-v","error","-xerror","-nostdin","-i",str(path),"-f","null","-"])
        if r.returncode:raise RuntimeError(r.stderr[-1500:])
        result.update(status="PASS",decodedFrames=24)
    except (OSError,ValueError,RuntimeError,KeyError,IndexError,subprocess.TimeoutExpired) as exc:
        result["reason"]=str(exc)
    return result

def run(vendor="amd"):
    report={"schema":1,"vendor":vendor,"productionCodec":"vp9",
            "hardwareVP9Certified":False,"gpuInferenceCertified":False,"checks":[]}
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        report["checks"].append({"encoder":"libvpx-vp9","status":"BLOCKED","reason":"FFmpeg/FFprobe missing"})
        return report
    r=invoke(["ffmpeg","-hide_banner","-encoders"])
    if r.returncode:raise RuntimeError("Cannot enumerate encoders")
    avail=advertised(r.stdout)
    suffix={"amd":"_amf","nvidia":"_nvenc","intel":"_qsv"}.get(vendor)
    candidates=[n for n in ENCODERS if n=="libvpx-vp9" or (vendor!="cpu" and (suffix is None or n.endswith(suffix)))]
    with tempfile.TemporaryDirectory() as t:
        for n in candidates:
            if n not in avail:
                report["checks"].append({"encoder":n,"status":"BLOCKED","reason":"Not advertised by FFmpeg","productionEligible":False})
            else:report["checks"].append(probe_one(n,t))
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--vendor",choices=("cpu","amd","nvidia","intel","all"),default="amd")
    p.add_argument("--report",type=Path,required=True)
    a=p.parse_args()
    report=run(a.vendor)
    with a.report.open("x",encoding="utf-8") as f:json.dump(report,f,indent=2)
    print(json.dumps(report,indent=2))
    raise SystemExit(0 if report["checks"][0]["status"]=="PASS" else 1)
