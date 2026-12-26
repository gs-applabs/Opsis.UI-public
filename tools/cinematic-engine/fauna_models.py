"""Review-only, explicit rights-cleared skeletal GLB admission.
No executable imports, external GLB resources or installer downloads.
"""
import argparse,hashlib,json,math,re,struct
from pathlib import Path
from urllib.request import build_opener,Request,HTTPRedirectHandler
from safe_runner import require_new_paths
from fauna_catalog import spec

SOURCE="https://vinish-models.pages.dev/birds/barn-owl.glb"
PAGE="https://vinish.dev/free-3d-models/birds"
LICENSE="https://creativecommons.org/licenses/by/4.0/"
CREDIT='"Barn Owl" by vinish.dev (https://vinish.dev/free-3d-models/), CC BY 4.0; animated path and framing by GS App Labs.'
LIMIT=16*1024**2
CLIPS={"Idle","Walk","Peck","Call","Fly","Glide"}

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise ValueError("unexpected bird source redirect")

def fetch(asset="barn-owl"):
    source=spec(asset)["source"]
    with build_opener(NoRedirect()).open(Request(source,headers={"User-Agent":"OPSIS offline fauna review"}),timeout=45) as res:
        if res.geturl()!=source:raise ValueError("unexpected source")
        raw=res.read(LIMIT+1)
    return raw

def inspect(raw,asset_id="barn-owl"):
    approved=spec(asset_id)
    if not 28<=len(raw)<=LIMIT:raise ValueError("GLB byte budget")
    magic,version,length=struct.unpack_from("<4sII",raw)
    if (magic,version,length)!=(b"glTF",2,len(raw)):raise ValueError("GLB header")
    chunks={};offset=12
    while offset<len(raw):
        if offset+8>len(raw):raise ValueError("truncated GLB chunk")
        n,kind=struct.unpack_from("<II",raw,offset);offset+=8
        if n%4 or offset+n>len(raw) or kind in chunks or kind not in (0x4e4f534a,0x004e4942):
            raise ValueError("invalid GLB chunk")
        if not chunks and kind!=0x4e4f534a:raise ValueError("GLB JSON must be first")
        chunks[kind]=raw[offset:offset+n];offset+=n
    if set(chunks)!={0x4e4f534a,0x004e4942}:raise ValueError("GLB requires embedded geometry")
    d=json.loads(chunks[0x4e4f534a]);asset=d.get("asset",{})
    if asset.get("version")!="2.0" or "vinish" not in str(asset.get("copyright","")).casefold():
        raise ValueError("missing source copyright")
    def check(v):
        if isinstance(v,dict):
            if "uri" in v:raise ValueError("external or data URI not allowed")
            for x in v.values():check(x)
        elif isinstance(v,list):
            for x in v:check(x)
    check(d)
    if d.get("cameras") or d.get("extensionsRequired") or len(d.get("nodes",[]))>512 or len(d.get("meshes",[]))>128 or len(d.get("accessors",[]))>4096:
        raise ValueError("GLB review complexity budget")
    if len(d.get("buffers",[]))!=1 or not 0<d["buffers"][0]["byteLength"]<=len(chunks[0x004e4942]):raise ValueError("GLB buffer")
    if not 1<=len(d.get("skins",[]))<=8 or not d.get("meshes"):raise ValueError("no skeletal mesh")
    joints={j for skin in d["skins"] for j in skin.get("joints",[])}
    if not 8<=len(joints)<=256 or any(type(j) is not int or not 0<=j<len(d["nodes"]) for j in joints):raise ValueError("joint budget")
    names=[q.get("name") for q in d.get("animations",[])]
    if not 2<=len(names)<=16 or len(set(names))!=len(names) or not set(approved["clips"]).issubset(names):
        raise ValueError("flight clips missing")
    if not all(type(q.get("count")) is int and 0<q["count"]<=500000 for q in d.get("accessors",[])):
        raise ValueError("accessor budget")
    triangles=0
    for m in d["meshes"]:
        for primitive in m["primitives"]:
            if primitive.get("mode",4)!=4:raise ValueError("non-triangle primitive")
            index=primitive.get("indices",primitive["attributes"]["POSITION"])
            triangles+=d["accessors"][index]["count"]//3
    if not 1000<=triangles<=150000:raise ValueError("bird triangle budget")
    return {"joints":len(joints),"clips":names,"triangles":triangles,"copyright":asset["copyright"]}

def validate(doc):
    if not isinstance(doc,dict) or set(doc)!={"asset","sha256","source","license","credit","center","radius","cycles","phase","clip"}:
        raise ValueError("invalid fauna fields")
    approved=spec(doc["asset"])
    if any(doc[k]!=approved[k] for k in ("source","license","credit")) or doc["clip"] not in approved["clips"]:
        raise ValueError("unapproved fauna source or clip")
    if not isinstance(doc["sha256"],str) or not re.fullmatch("[a-f0-9]{64}",doc["sha256"]):raise ValueError("invalid fauna digest")
    for field in ("center","radius"):
        q=doc[field]
        if not isinstance(q,list) or len(q)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>50 for x in q):raise ValueError("invalid flight path")
    if not .2<=doc["radius"][0]<=12 or not .2<=doc["radius"][1]<=12 or not 0<=doc["radius"][2]<=2:raise ValueError("invalid path radius")
    if approved["mode"]=="flight" and doc["center"][2]-doc["radius"][2]<.4:raise ValueError("invalid flight clearance")
    if approved["mode"]=="ground" and (doc["radius"][2]!=0 or abs(doc["center"][2])> .001):raise ValueError("ground gait requires level zero plane")
    if type(doc["cycles"]) is not int or not 1<=doc["cycles"]<=4 or type(doc["phase"]) not in (int,float) or not math.isfinite(doc["phase"]) or abs(doc["phase"])>2*math.pi:raise ValueError("invalid flight cadence")
    return doc

def position(doc,t):
    theta=2*math.pi*doc["cycles"]*t+doc["phase"]
    x,y,z=doc["center"];rx,ry,rz=doc["radius"]
    vx=-rx*math.sin(theta);vy=ry*math.cos(theta)
    if spec(doc["asset"])["mode"]=="ground" and doc["clip"] in ("Idle","Sit","Bark"):return (x,y,z),doc["phase"]
    return (x+rx*math.cos(theta),y+ry*math.sin(theta),z+rz*math.sin(theta*2)),math.atan2(vy,vx)+math.pi/2

def stage_model(doc,source,stage):
    validate(doc)
    source=Path(source).resolve();original=source/(doc["asset"]+".glb")
    if original.is_symlink() or not original.is_file() or not original.resolve().is_relative_to(source) or original.stat().st_size>LIMIT:raise ValueError("unsafe fauna file")
    raw=original.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=doc["sha256"]:raise ValueError("fauna hash mismatch")
    info=inspect(raw,doc["asset"])
    if doc["clip"] not in info["clips"]:raise ValueError("fauna clip missing")
    with (Path(stage)/(doc["asset"]+".glb")).open("xb") as f:f.write(raw)

def acquire(root,reader=None,asset="barn-owl"):
    approved=spec(asset)
    root=Path(root);require_new_paths((root,));raw=reader() if reader else fetch(asset);info=inspect(raw,asset)
    root.mkdir(parents=True)
    (root/(asset+".glb")).write_bytes(raw)
    receipt={**{k:approved[k] for k in ("asset","source","license","credit")},"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw),**info,"approved":False}
    (root/"source-receipt.json").write_text(json.dumps(receipt,indent=2))
    (root/"CREDITS.txt").write_text(approved["credit"]+"\n"+approved["license"]+"\n"+approved["page"]+"\n",encoding="utf-8")
    return receipt
