"""Fail-closed production admission. No installation, approval grant or re-encoding."""
import argparse, hashlib, json, math, subprocess
from pathlib import Path
from asset_registry import admit_approved_media, SHA256
from quality import technical_report
from production_temporal import screen_candidate

def pinned_scene(queue, scene_id):
    scenes=json.loads(Path(queue).read_text(encoding="utf-8"))["scenes"]
    matches=[s for s in scenes if s["id"]==scene_id]
    if len(matches)!=1:
        raise ValueError("unknown or duplicate scene ID")
    s=matches[0]
    if (s.get("finalApproved") is not True or not s.get("state","").startswith("approved-")
        or s.get("excludedFromInstaller") or s.get("excludedFromProductionUntilReview")):
        raise ValueError("scene blocked or not approved")
    # Current validated media, not historical prototype.
    v=s.get("validation",{})
    digest=v.get("sha256","")
    if not SHA256.fullmatch(digest):
        raise ValueError("missing canonical approved digest")
    return s,digest

def stream_profile(path):
    raw=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(path)]))
    streams=raw["streams"]
    if len(streams)!=1 or streams[0].get("codec_type")!="video":
        raise ValueError("expected exactly one video stream, no audio or other streams")
    s=streams[0]
    w,h=s["width"],s["height"]
    if (w,h) not in {(1920,1080),(3840,2160)}:
        raise ValueError("not a supported production resolution")
    if s["codec_name"]!="vp9" or s.get("pix_fmt")!="yuv420p":
        raise ValueError("expected VP9 yuv420p")
    if s.get("r_frame_rate")!="60/1" or s.get("avg_frame_rate")!="60/1":
        raise ValueError("expected 60 FPS")
    if "webm" not in raw["format"].get("format_name","").split(","):
        raise ValueError("expected WebM container family")
    seconds=float(raw["format"]["duration"])
    if not math.isfinite(seconds) or not 29.98<=seconds<=60.02 or abs(seconds-round(seconds))>=.02:
        raise ValueError("expected whole-second duration 30..60")
    return w,h,60,round(seconds)

def certify(queue,scene_id,media,approval):
    scene,expected=pinned_scene(queue,scene_id)
    if approval.get("mediaSHA256")!=expected:
        raise ValueError("approval digest differs from canonical queue")
    admitted=admit_approved_media(queue,scene_id,media,approval)
    w,h,fps,duration=stream_profile(media)
    report=technical_report(media,w,h,fps,duration)
    if report.get("sha256")!=expected or admitted["sha256"]!=expected:
        raise ValueError("media changed during certification")
    temporal=screen_candidate(media,w,h,fps,duration,None)["temporalScreening"]
    if temporal.get("mediaSHA256")!=expected:
        raise ValueError("media changed during temporal certification")
    # Re-check the current canonical queue and the actual bytes after the
    # expensive full decode. A concurrent revocation must fail closed.
    if admit_approved_media(queue,scene_id,media,approval)["sha256"]!=expected:
        raise ValueError("media changed after temporal certification")
    return {"schema":1,"sceneId":scene_id,"canonicalSHA256":expected,
            "approvalVerified":True,"technicalPass":True,
            "width":w,"height":h,"fps":fps,"durationSeconds":duration,
            "report":report,"temporalScreening":temporal,"manualVisualReviewRequired":True,
            "nativeInstallerCertified":False,"nativePlaybackCertified":False}

def write_new_json(path,doc):
    with Path(path).open("x",encoding="utf-8") as f:
        json.dump(doc,f,indent=2);f.write("\n")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("queue","media","approval","report"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--scene",required=True)
    a=p.parse_args()
    doc=certify(a.queue,a.scene,a.media,json.loads(a.approval.read_text(encoding="utf-8")))
    write_new_json(a.report,doc)
    print(json.dumps(doc,indent=2))
