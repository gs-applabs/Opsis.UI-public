"""Actual barn owl skeletal review, not a finished wallpaper."""
import argparse,json
from pathlib import Path
from fauna_models import acquire,validate
from fauna_catalog import spec,CATALOG
from cycles_animation import validate_animation

def build(receipt,clip=None):
    bird={k:receipt[k] for k in ("asset","sha256","source","license","credit")}
    info=spec(bird["asset"]);ground=info["mode"]=="ground"
    bird.update(center=[0,0,0] if ground else [0,0,1.8],radius=[.6,.6,0] if ground else [1.3,1.1,.12],cycles=1,phase=.5,clip=clip or info["default"])
    if bird["asset"]=="barn-owl" and clip is None:bird.update(center=[0,0,1.4],radius=[.55,.65,.12])
    validate(bird)
    scene={"camera":{"position":[3.6,-4.7,2.4],"target":[0,0,1.3]},
      "objects":[{"vertices":[[-9,-9,0],[9,-9,0],[9,9,0],[-9,9,0]],"faces":[[0,1,2],[0,2,3]],"position":[0,0,0],"color":[.15,.18,.16],"ior":1.5,"glass":False}],
      "lights":[{"position":[-3,-3,4],"power":420},{"position":[3,2,4],"power":280}],
      "environment":{"color":[.56,.63,.77],"strength":.55,"sunDirection":[-.4,.2,.9],"sunEnergy":1.1,"sunColor":[1,.92,.78]},"fauna":bird}
    if ground:scene["camera"]={"position":[2.8,-3.3,1.35],"target":[0,0,.4]}
    return validate_animation({"scene":scene,"frames":72 if ground else 48,"fps":24,"tracks":[]})

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--output",required=True,type=Path);p.add_argument("--asset",choices=sorted(CATALOG),default="barn-owl");p.add_argument("--clip");a=p.parse_args()
    receipt=acquire(a.output,asset=a.asset);anim=build(receipt,a.clip)
    for name,d in (("owl-scene.json",anim["scene"]),("owl-motion.json",anim)):
        (a.output/name).write_text(json.dumps(d,indent=2))
