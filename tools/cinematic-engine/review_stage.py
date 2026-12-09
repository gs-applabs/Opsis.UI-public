"""Disposable single-writer staging harness. Never install to a live OPSIS folder."""
import hashlib,json,os,re,shutil
from pathlib import Path
from asset_registry import admit_approved_media
from safe_runner import require_new_paths
from PIL import Image

MARKER=".opsis-review-r31"
NAMES=("wallpaper.webm","poster.webp","index.html","opsis-wallpaper.json")
PAGE=b'<!doctype html><meta charset="utf-8"><video src="wallpaper.webm" autoplay muted loop playsinline></video>'
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def plain(p):
    p=Path(p)
    if p.is_symlink() or (p.exists() and getattr(p.stat(),"st_file_attributes",0)&1024):raise ValueError("unsafe reparse point")
    return p
def init(root):
    root=Path(root).absolute();require_new_paths([root]);root.mkdir()
    (root/MARKER).write_text("isolated",encoding="ascii")
    (root/"wallpapers/packs/opsis-100").mkdir(parents=True)
    (root/"transactions").mkdir()
    return root
def paths(root,scene):
    root=plain(Path(root).absolute())
    if not plain(root/MARKER).is_file() or (root/MARKER).read_text(encoding="ascii")!="isolated" or (root/"Opsis.exe").exists():raise ValueError("sandbox required")
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,79}",scene) or scene.replace("-","").replace("_","") in ("athens","ancientathens","ancientathenscore"):raise ValueError("invalid scene")
    for x in ("wallpapers","wallpapers/packs","wallpapers/packs/opsis-100","transactions"):
        if not plain(root/x).is_dir():raise ValueError("missing sandbox directory")
    return plain(root/"wallpapers/packs/opsis-100"/scene),plain(root/"transactions"/scene)
def inventory(folder):
    folder=plain(folder)
    if not folder.is_dir() or set(x.name for x in folder.iterdir())!=set(NAMES):raise ValueError("invalid inventory")
    return {n:sha(plain(folder/n)) for n in NAMES}
def prepare(root,queue,scene,media,approval,poster):
    dest,tx=paths(root,scene);require_new_paths([dest,tx])
    media=plain(media);poster=plain(poster)
    admitted=admit_approved_media(queue,scene,media,approval)
    if media.stat().st_size>1024**3 or poster.stat().st_size>16*1024**2:raise ValueError("payload budget")
    tx.mkdir();folder=tx/"payload";folder.mkdir()
    shutil.copyfile(media,folder/"wallpaper.webm")
    if sha(folder/"wallpaper.webm")!=admitted["sha256"]:raise ValueError("media changed")
    with Image.open(poster) as im:
        if im.format!="WEBP" or getattr(im,"n_frames",1)!=1 or not 1<=im.width<=3840 or not 1<=im.height<=2160:raise ValueError("invalid poster")
        im.convert("RGB").save(folder/"poster.webp","WEBP",lossless=True)
    (folder/"index.html").write_bytes(PAGE)
    (folder/"opsis-wallpaper.json").write_text(json.dumps({"WallpaperId":scene,"Name":scene,"Collection":"OPSIS 100 3D Wallpapers","Category":"Abstract"}),encoding="utf-8")
    receipt={"scene":scene,"files":inventory(folder),"scope":"isolated-review-only"}
    with (tx/"receipt.json").open("x",encoding="utf-8") as f:json.dump(receipt,f);f.flush();os.fsync(f.fileno())
    return receipt
def recover(root,queue,scene,approval):
    """Call after staging process exited; no live migration or power-loss guarantee."""
    dest,tx=paths(root,scene);receipt=plain(tx/"receipt.json")
    if not receipt.is_file():raise ValueError("incomplete transaction")
    doc=json.loads(receipt.read_text(encoding="utf-8"))
    if doc.get("scene")!=scene or doc.get("scope")!="isolated-review-only":raise ValueError("invalid receipt")
    src=plain(tx/"payload")
    if dest.exists() and src.exists():raise FileExistsError("destination exists")
    folder=dest if dest.exists() else src
    if inventory(folder)!=doc["files"]:raise ValueError("payload digest mismatch")
    if (folder/"index.html").read_bytes()!=PAGE or json.loads((folder/"opsis-wallpaper.json").read_text(encoding="utf-8")).get("WallpaperId")!=scene:raise ValueError("identity mismatch")
    admit_approved_media(queue,scene,folder/"wallpaper.webm",approval)
    if dest.exists():return True
    require_new_paths([dest]);os.rename(src,dest)
    return False
