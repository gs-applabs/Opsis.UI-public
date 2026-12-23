"""Bounded original canyon review recipe for the existing Cycles renderer.
Uses explicitly selected Poly Haven CC0 material maps, not a photo/video backdrop.
Network acquisition is an explicit producer-only operation, never an installer action.
"""
import argparse,hashlib,json,math,re,shutil,tempfile
from pathlib import Path
from urllib.parse import urlsplit
from PIL import Image
from polyhaven_review import read_remote,checked_url,MAX,LICENSE,TERMS
from safe_runner import require_new_paths
from cycles_scene import validate_scene
from cycles_animation import validate_animation

ASSETS=("rock_2","coast_sand_rocks_02")
SLOTS={"base_color":("diff","diffuse"),"roughness":("rough","roughness"),"normal":("nor_gl","normal_gl","normalgl")}
def select_map(doc,slot):
    if "data" in doc:
        if doc.get("message")!="OK" or not isinstance(doc["data"],dict):raise ValueError("invalid provider envelope")
        doc=doc["data"]
    keys=[k for k in doc if isinstance(k,str) and k.casefold() in SLOTS[slot]]
    if len(keys)!=1:raise ValueError("missing or ambiguous map "+slot+": "+str(list(doc)[:20]))
    formats=doc[keys[0]]["2k"]
    choices={k.casefold():v for k,v in formats.items()}
    for ext in ("jpg","png"):
        if ext in choices:
            item=choices[ext];url=checked_url(item["url"]);size=item["size"];md5=item["md5"]
            if urlsplit(url).hostname=="api.polyhaven.com" or type(size) is not int or not 0<size<=MAX or not isinstance(md5,str) or not re.fullmatch("[0-9a-fA-F]{32}",md5):
                raise ValueError("invalid provider file metadata")
            return ext,url,size,md5.lower()
    raise ValueError("no supported 2K map format")

def acquire(root,reader=read_remote,*,assets=ASSETS):
    if tuple(assets) not in (ASSETS,('pine_bark','forrest_ground_01')):
        raise ValueError('only explicitly reviewed source sets are allowed')
    root=Path(root);require_new_paths((root,))
    root.parent.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(root.parent).free<512*1024**2:raise RuntimeError("insufficient asset staging disk")
    records={}
    with tempfile.TemporaryDirectory(prefix=".canyon-source-",dir=root.parent) as tmp:
        stage=Path(tmp)/"source";stage.mkdir()
        for asset in assets:
            raw=reader("https://api.polyhaven.com/files/"+asset,1024**2)
            doc=json.loads(raw);(stage/(asset+"-provider.json")).write_bytes(raw)
            maps={}
            for slot in SLOTS:
                ext,url,size,md5=select_map(doc,slot)
                data=reader(url,MAX)
                if len(data)!=size or hashlib.md5(data,usedforsecurity=False).hexdigest()!=md5:raise ValueError("provider map checksum mismatch")
                name=asset+"-"+slot+"."+ext;path=stage/name;path.write_bytes(data)
                with Image.open(path) as im:
                    if im.size!=(2048,2048) or im.format!=("JPEG" if ext=="jpg" else "PNG"):raise ValueError("unexpected material image")
                    im.load()
                maps[slot]={"path":name,"sha256":hashlib.sha256(data).hexdigest(),"source":"https://polyhaven.com/a/"+asset,"license":"CC0-1.0"}
                records[name]={"asset":asset,"slot":slot,"url":url,"bytes":size,"providerMD5":md5,"sha256":maps[slot]["sha256"],"apiMetadataSHA256":hashlib.sha256(raw).hexdigest()}
            (stage/(asset+"-maps.json")).write_text(json.dumps(maps,indent=2))
        (stage/"source-receipt.json").write_text(json.dumps({"credit":"Powered by Poly Haven","licenseURL":LICENSE,"apiTerms":TERMS,"files":records,"approved":False,"installerEligible":False},indent=2))
        require_new_paths((root,));stage.rename(root)
    return records

def grid(nx,ny,position,uvs,flip=False):
    v=[];uv=[];f=[]
    for j in range(ny+1):
        for i in range(nx+1):
            u=i/nx;t=j/ny;v.append(list(position(u,t)));uv.append(list(uvs(u,t)))
    for j in range(ny):
        for i in range(nx):
            a=j*(nx+1)+i;b=a+1;c=a+nx+1;d=c+1
            f.extend(([a,c,b],[b,c,d]) if flip else ([a,b,c],[b,d,c]))
    return v,f,uv

def center(y):
    # A progressively curving valley: far walls occlude the artificial end.
    return .65*math.sin(y*.24)+.026*max(0,y-3)**2

def wall_x(y,z,side):
    # Erosion strata are warped independently on each bank and interrupted by
    # asymmetric buttresses, rather than a repeating sinusoidal tube.
    phase=y*.18+side*2.7
    strata=.22*math.sin(z*4.1+.65*math.sin(phase))+.09*math.sin(z*11.7+y*.48)
    buttress=.85*math.sin(phase)+.36*math.sin(y*.64+side*1.9)+.14*math.sin(y*2.6+z*.82+side)
    fracture=.10*math.sin(y*4.3+z*2.8)+.065*math.sin(y*8.1-z*6.2)
    return center(y)+side*(4.4+.22*z+strata+buttress+fracture)

def material(root,asset):
    maps=json.loads((root/(asset+"-maps.json")).read_text())
    if set(maps)!=set(SLOTS):raise ValueError("incomplete maps")
    return maps
def obj(mesh,maps=None,glass=False):
    v,f,uv=mesh
    out={"vertices":v,"faces":f,"position":[0,0,0],"color":[.92,.98,.98] if glass else [.5,.5,.5],"ior":1.333 if glass else 1.5,"glass":glass}
    if maps:out["pbr"]={"roughness":.8,"uv":uv,"textures":maps}
    return out

def build(root,frames=8,fps=8):
    root=Path(root);rock=material(root,ASSETS[0]);soil=material(root,ASSETS[1])
    objects=[]
    # Two distinct mesh surfaces, triangulated with world-space UVs.
    for side in (-1,1):
        def wall(u,v):
            y=-7+52*u;z=.02+(8.8+1.45*math.sin(y*.23+side)+.72*math.sin(y*.81+side*2)+.32*math.sin(y*2.2))*v
            return wall_x(y,z,side),y,z
        objects.append(obj(grid(120,58,wall,lambda u,v:(u*26,v*5),flip=side==1),rock))
        objects[-1]["smooth"]=True
        objects[-1]["pbr"]["tint"]=[1.,.72,.51]
    # Continuous gravel riverbed and banks, under a narrow dielectric surface.
    def bed(u,v):
        y=-7+52*v;x=center(y)+(u-.5)*20
        distance=abs(x-center(y))
        bank=max(0,min(1,(distance-1.75)/1.9))
        z=-.21+.53*bank*bank*(3-2*bank)+.035*math.sin(x*5+y*3)*math.sin(y*4)
        return x,y,z
    objects.append(obj(grid(64,100,bed,lambda u,v:(u*8,v*22)),soil))
    def river(u,v):
        y=-7+52*v;return center(y)+(u-.5)*4.2,y,.075
    objects.append(obj(grid(36,100,river,lambda u,v:(u,v)),glass=True))
    scene={"camera":{"position":[center(-4)+.15,-4,2.0],"target":[center(13),13,2.1]},
           "objects":objects,"lights":[{"position":[-2,5,7],"power":80}],
           "environment":{"color":[.46,.63,.88],"strength":.48,"sunDirection":[-.46,-.34,.82],"sunEnergy":2.7,"sunColor":[1,.79,.57],"skyGradient":True}}
    anim={"scene":scene,"frames":frames,"fps":fps,"tracks":[{"object":3,"cycles":1,"translation":[0,0,0],"rotationAxes":[0,0,0],"surfaceWave":{"amplitude":.027,"wavelength":.68,"direction":[.23,.97],"weights":[min(1.,i/5,(36-i)/5,j/5,(100-j)/5) for j in range(101) for i in range(37)]}}]}
    return validate_animation(anim)
def write_recipes(root):
    root=Path(root);anim=build(root)
    for name,doc in (("canyon-scene.json",anim["scene"]),("canyon-motion.json",anim)):
        with (root/name).open("x",encoding="utf-8") as f:json.dump(doc,f,separators=(",",":"))
    return anim

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--output",required=True,type=Path);a=p.parse_args()
    acquire(a.output);write_recipes(a.output)
