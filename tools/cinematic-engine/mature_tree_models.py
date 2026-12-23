"""Bounded review of one version-pinned CC0 mature Scots pine source.
Convert self-contained static GLB to the existing hash-pinned glTF staging format.
No new renderer, external resource access, executable scripts or automatic approval.
"""
import json,struct,hashlib
from urllib.request import build_opener,Request,HTTPRedirectHandler

ASSET="scots_pine_v1"
PAGE="https://tevy.dev/models/scots-pine"
SOURCE="https://tevy.dev/models/scots-pine/v1/lod0.glb"
LIMIT=12*1024**2

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise ValueError("unexpected mature tree redirect")

def fetch():
    with build_opener(NoRedirect()).open(Request(SOURCE,headers={"User-Agent":"OPSIS offline mature woodland review"}),timeout=45) as res:
        if res.geturl()!=SOURCE:raise ValueError("unexpected mature tree source")
        return res.read(LIMIT+1)

def convert(raw):
    if not 28<=len(raw)<=LIMIT:raise ValueError("tree GLB byte budget")
    if struct.unpack_from("<4sII",raw)!=(b"glTF",2,len(raw)):raise ValueError("tree GLB header")
    chunks={};offset=12
    while offset<len(raw):
        if offset+8>len(raw):raise ValueError("truncated GLB chunk")
        n,kind=struct.unpack_from("<II",raw,offset);offset+=8
        if n%4 or offset+n>len(raw) or kind in chunks or kind not in (0x4e4f534a,0x004e4942):raise ValueError("invalid tree GLB chunk")
        if not chunks and kind!=0x4e4f534a:raise ValueError("JSON must be first")
        chunks[kind]=raw[offset:offset+n];offset+=n
    if set(chunks)!={0x4e4f534a,0x004e4942}:raise ValueError("tree GLB requires embedded geometry")
    d=json.loads(chunks[0x4e4f534a]);buf=chunks[0x004e4942]
    if d.get("asset",{}).get("version")!="2.0" or not d.get("meshes") or any(d.get(k) for k in ("skins","animations","cameras","extensionsRequired")):
        raise ValueError("expected static tree mesh")
    def check(v):
        if isinstance(v,dict):
            if "uri" in v:raise ValueError("external tree resource")
            for x in v.values():check(x)
        elif isinstance(v,list):
            for x in v:check(x)
    check(d)
    if len(d.get("nodes",[]))>128 or len(d["meshes"])>64 or len(d.get("accessors",[]))>512:raise ValueError("tree GLB object budget")
    if len(d.get("buffers",[]))!=1 or not 0<d["buffers"][0]["byteLength"]<=len(buf):raise ValueError("tree buffer bounds")
    if any(type(a.get("count")) is not int or not 0<a["count"]<=500000 for a in d.get("accessors",[])):raise ValueError("tree accessor budget")
    tris=0
    for m in d["meshes"]:
        for primitive in m["primitives"]:
            if primitive.get("mode",4)!=4:raise ValueError("non-triangle tree primitive")
            ix=primitive.get("indices",primitive["attributes"]["POSITION"])
            count=d["accessors"][ix]["count"]
            if count%3:raise ValueError("invalid triangle count")
            tris+=count//3
    if not 1000<=tris<=100000:raise ValueError("tree triangle budget")
    d["buffers"][0]["uri"]="model.bin"
    return {"model.gltf":json.dumps(d,separators=(",",":")).encode(),"model.bin":buf},{"originalGLBSHA256":hashlib.sha256(raw).hexdigest(),"triangles":tris,"bytes":len(raw),"source":SOURCE,"license":"CC0-1.0"}
