"""Explicit CC0 glTF acquisition and offline staging for the existing Cycles worker.
Only explicitly curated sets; no .blend, executable content or runtime downloads.
"""
import hashlib,json,math,re,shutil,tempfile
from pathlib import Path
from urllib.parse import urlsplit
from PIL import Image
from polyhaven_review import read_remote,checked_url
from safe_runner import require_new_paths

from nature_catalog import BASE as ASSETS, SETS, CATALOG, PLACEMENT_LIMITS
from mature_tree_models import ASSET as MATURE_ASSET, PAGE as MATURE_PAGE, fetch as fetch_mature, convert as convert_mature
LIMIT=128*1024**2
TOTAL=384*1024**2
def relative(name):
    if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9._/-]+",name) or any(x in ("",".","..") for x in name.split("/")) or Path(name).suffix.lower() not in (".gltf",".bin",".jpg",".jpeg",".png"):
        raise ValueError("unsafe model dependency")
    return name

def dependencies(raw):
    d=json.loads(raw)
    if d.get("asset",{}).get("version")!="2.0" or not d.get("meshes") or any(d.get(k) for k in ("animations","skins","cameras")):
        raise ValueError("expected static glTF 2.0 mesh")
    names=set()
    def walk(v):
        if isinstance(v,dict):
            for k,x in v.items():
                if k=="uri": names.add(relative(x))
                else: walk(x)
        elif isinstance(v,list):
            for x in v:walk(x)
    walk(d)
    if any(n.endswith(".gltf") for n in names):raise ValueError("nested glTF forbidden")
    return names

def download(item,reader,remaining):
    url=checked_url(item["url"]);size=item["size"];md5=item["md5"]
    if urlsplit(url).hostname=="api.polyhaven.com" or type(size) is not int or not 0<size<=min(LIMIT,remaining) or not isinstance(md5,str) or not re.fullmatch("[a-fA-F0-9]{32}",md5):
        raise ValueError(f"invalid model download metadata: {Path(urlsplit(url).path).name}, bytes={size!r}, checksum_present={isinstance(md5,str)}, remaining={remaining}")
    raw=reader(url,size)
    if len(raw)!=size or hashlib.md5(raw,usedforsecurity=False).hexdigest()!=md5.lower():
        raise ValueError("model provider checksum mismatch")
    return raw

def acquire(root,reader=read_remote,assets=ASSETS,mature_reader=fetch_mature):
    assets=tuple(assets)
    if assets not in SETS:raise ValueError("unapproved acquisition set")
    root=Path(root);require_new_paths((root,));root.parent.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(root.parent).free<TOTAL*2:raise RuntimeError("model staging disk")
    records=[];remaining=TOTAL
    with tempfile.TemporaryDirectory(dir=root.parent,prefix=".vegetation-") as tmp:
        stage=Path(tmp)/"models";stage.mkdir()
        for asset in assets:
            if asset==MATURE_ASSET:
                converted,info=convert_mature(mature_reader())
                size=sum(map(len,converted.values()))
                if size>remaining:raise ValueError("mature tree staging budget")
                remaining-=size;folder=stage/asset;folder.mkdir()
                files={}
                for name,raw in converted.items():
                    (folder/name).write_bytes(raw);files[name]=hashlib.sha256(raw).hexdigest()
                (folder/"source-receipt.json").write_text(json.dumps(info,indent=2))
                records.append({"asset":asset,"files":files,"source":MATURE_PAGE,"license":"CC0-1.0"})
                continue
            data=json.loads(reader("https://api.polyhaven.com/files/"+asset,1024**2))
            if "data" in data:
                if data.get("message")!="OK":raise ValueError("provider envelope")
                data=data["data"]
            item=data["gltf"]["1k"]["gltf"]
            raw=download(item,reader,remaining);remaining-=len(raw)
            names=dependencies(raw);includes=item.get("include",{})
            if not names or not names.issubset(includes) or len(names)>32:raise ValueError("incomplete model dependency inventory")
            folder=stage/asset;folder.mkdir()
            files={}
            def save(name,raw):
                path=folder/relative(name);path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
                files[name]=hashlib.sha256(raw).hexdigest()
            save("model.gltf",raw)
            for name in sorted(names):
                raw=download(includes[name],reader,remaining);remaining-=len(raw);save(name,raw)
            records.append({"asset":asset,"files":files,"source":"https://polyhaven.com/a/"+asset,"license":"CC0-1.0"})
        (stage/"receipt.json").write_text(json.dumps({"models":records,"credit":"Powered by Poly Haven","approved":False},indent=2))
        require_new_paths((root,));stage.rename(root)
    return records

def validate(models):
    if not isinstance(models,list) or tuple(m.get("asset") for m in models if isinstance(m,dict)) not in SETS or any(not isinstance(m,dict) for m in models):raise ValueError("unapproved vegetation model set")
    for m in models:
        if set(m) not in ({"asset","files","source","license","placements"},{"asset","files","source","license","placements","wind"}) or m["license"]!="CC0-1.0" or m["source"]!=(MATURE_PAGE if m["asset"]==MATURE_ASSET else "https://polyhaven.com/a/"+m["asset"]):raise ValueError("invalid model receipt")
        if "wind" in m and (type(m["wind"]) not in (int,float) or not 0<=m["wind"]<=CATALOG[m["asset"]]["wind"]):raise ValueError("unapproved wind amplitude")
        f=m["files"]
        if not isinstance(f,dict) or not 2<=len(f)<=33 or "model.gltf" not in f:raise ValueError("model file inventory")
        for name,digest in f.items():
            relative(name)
            if not isinstance(digest,str) or not re.fullmatch("[a-f0-9]{64}",digest):raise ValueError("model digest")
        placements=m["placements"]
        if not isinstance(placements,list) or not 1<=len(placements)<=PLACEMENT_LIMITS.get(m["asset"],128):raise ValueError("placement budget")
        for q in placements:
            if not isinstance(q,list) or len(q)!=5 or any(type(x) not in (float,int) or not math.isfinite(x) for x in q) or any(abs(x)>100 for x in q[:3]) or not .1<=q[3]<=18 or abs(q[4])>2*math.pi:raise ValueError("invalid model placement")
    return models

def stage_models(models,source,stage):
    validate(models);remaining=TOTAL
    source=Path(source).resolve();stage=Path(stage)
    for m in models:
        folder=source/"vegetation"/m["asset"]
        target=stage/"vegetation"/m["asset"]
        for name,digest in m["files"].items():
            f=folder/name
            if any(x.is_symlink() for x in (f,*f.parents) if x.is_relative_to(source)) or not f.resolve().is_relative_to(source) or not f.is_file():raise ValueError("unsafe or missing local model")
            size=f.stat().st_size
            if not 0<size<=min(LIMIT,remaining):raise ValueError("model byte budget")
            raw=f.read_bytes();remaining-=len(raw)
            if len(raw)!=size or hashlib.sha256(raw).hexdigest()!=digest:raise ValueError("model hash mismatch")
            if f.suffix.lower() in (".jpg",".jpeg",".png"):
                with Image.open(f) as im:
                    if im.format not in ("JPEG","PNG") or im.width*im.height>16777216:raise ValueError("model image budget")
                    im.verify()
            out=target/name;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(raw)
        if dependencies((target/"model.gltf").read_bytes())!=set(m["files"])-{"model.gltf"}:raise ValueError("model dependency mismatch")
