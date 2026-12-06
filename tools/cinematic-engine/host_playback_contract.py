"""Read-only pinned OPSIS wallpaper host interface and canonical media admission."""
import argparse,hashlib,json,subprocess
from pathlib import Path
from asset_registry import admit_approved_media

CONTRACT=Path(__file__).with_name("host-playback-r30.json")
def load_contract(path=None):return json.loads(Path(path or CONTRACT).read_text(encoding="utf-8"))
def git(root,*args):return subprocess.check_output(["git","-C",str(root),*args],stderr=subprocess.STDOUT,timeout=30)
def blob(raw):return hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()

def validate_sources(c,sources):
    if set(sources)!={x["path"] for x in c["files"]}:raise ValueError("host source inventory mismatch")
    for x in c["files"]:
        if blob(sources[x["path"]])!=x["gitBlob"]:raise ValueError("host source digest mismatch: "+x["path"])
    cs=sources["src/Widgets/WallpaperWindow.cs"].decode("utf-8-sig");html=sources["src/Widgets/wallpaper/index.html"].decode("utf-8-sig")
    required_cs=('".webm"','public string GetCurrentVideoUri()','public string AdvanceVideo()','public async Task SetPausedAsync(bool paused)','new Uri(path).AbsoluteUri','AddHostObjectToScript("wallpaper", _bridge)')
    required_html=('async function playCurrentVideo()', 'await b.GetCurrentVideoUri()', 'await b.AdvanceVideo()', 'window.motionDeskSetPaused =', 'activeVideo().pause()', 'activeVideo().play()', 'currentVideoUri === uri', '<video id="videoA"', '<video id="videoB"')
    if not all(x in cs for x in required_cs) or not all(x in html for x in required_html):raise ValueError("host playback interface changed")
    return {"sourceContractVerified":True,"hostRevision":c["revision"],"files":len(sources),"nativePlaybackCertified":False,"desktopIntegrationCertified":False}

def verify_host(root,contract=None):
    root=Path(root).resolve();c=load_contract(contract)
    if Path(git(root,"rev-parse","--show-toplevel").decode().strip()).resolve()!=root:raise ValueError("host root must be repository root")
    if git(root,"rev-parse","HEAD").decode().strip()!=c["revision"]:raise ValueError("host revision differs from pinned contract")
    sources={}
    for x in c["files"]:
        path=x["path"];raw=git(root,"show","HEAD:"+path);work=root/path
        if work.is_symlink() or not work.is_file() or work.read_bytes().replace(b"\r\n",b"\n")!=raw.replace(b"\r\n",b"\n"):raise ValueError("host working source modified: "+path)
        sources[path]=raw
    return validate_sources(c,sources)

def playback_intent(queue,scene_id,media,approval):
    media=Path(media)
    if media.is_symlink() or not media.is_file():raise ValueError("invalid media file")
    admitted=admit_approved_media(queue,scene_id,media,approval)
    media=media.resolve()
    return {"schema":1,"sceneId":scene_id,"canonicalSHA256":admitted["sha256"],"approvalVerified":True,"localMediaUri":media.as_uri(),"hostOperation":"WallpaperSettings.AddVideoFiles","videoPath":str(media),"requestedMode":"Video","requiresUserSelection":True,"settingsWritten":False,"installed":False,"nativePlaybackCertified":False}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--host-root",type=Path,required=True);p.add_argument("--contract",type=Path,help="pinned contract; default is the historical R30 revision");p.add_argument("--queue",type=Path);p.add_argument("--scene");p.add_argument("--media",type=Path);p.add_argument("--approval",type=Path);p.add_argument("--report",type=Path)
    a=p.parse_args();result=verify_host(a.host_root,a.contract)
    fields=(a.queue,a.scene,a.media,a.approval)
    if any(fields):
        if not all(fields):p.error("queue, scene, media and approval must be supplied together")
        result["intent"]=playback_intent(a.queue,a.scene,a.media,json.loads(a.approval.read_text(encoding="utf-8")))
    if a.report:
        with a.report.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(result,indent=2))
