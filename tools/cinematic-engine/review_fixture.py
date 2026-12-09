import hashlib,json,subprocess,sys
from pathlib import Path
from PIL import Image
from review_stage import init,prepare,recover
root=Path(sys.argv[1]).resolve();host=Path(sys.argv[2]).resolve();root.mkdir();sandbox=init(root/"sandbox")
video=root/"fixture.webm";poster=root/"poster.webp";queue=root/"queue.json"
def run(cmd):subprocess.run(cmd,check=True,timeout=180)
run(["ffmpeg","-v","error","-n","-f","lavfi","-i","testsrc2=size=192x108:rate=12","-t","2","-an","-c:v","libvpx-vp9","-pix_fmt","yuv420p","-threads","2",str(video)])
Image.new("RGB",(192,108),(20,40,60)).save(poster,"WEBP")
sha=hashlib.sha256(video.read_bytes()).hexdigest();scene="r31-fixture";approval={"sceneId":scene,"approved":True,"mediaSHA256":sha}
queue.write_text(json.dumps({"scenes":[{"id":scene,"state":"approved-test","finalApproved":True,"validation":{"sha256":sha}}]}))
project=Path(__file__).with_name("catalog-smoke")/"CatalogSmoke.csproj"
def catalog(mode):run(["dotnet","run","--project",str(project),"-p:HostRoot="+str(host),"--",str(sandbox),scene,mode])
prepare(sandbox,queue,scene,video,approval,poster);catalog("absent")
assert not recover(sandbox,queue,scene,approval);catalog("present")
assert recover(sandbox,queue,scene,approval)
run(["ffmpeg","-v","error","-xerror","-i",str(sandbox/"wallpapers/packs/opsis-100"/scene/"wallpaper.webm"),"-f","null","-"])
