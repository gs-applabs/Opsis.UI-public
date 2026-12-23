"""Integrated, rights-cleared woodland + skeletal owl review.
Use the existing native Cycles producer, not a new renderer or a photo plate.
"""
import argparse,json,math,shutil,tempfile
from pathlib import Path
from firefly_scanned_scene import ASSETS,build,forest_ground
from nature_catalog import FOREST
from canyon_scanned_scene import acquire as acquire_maps
from vegetation_models import acquire as acquire_plants
from fauna_models import acquire as acquire_owl,position,validate as validate_bird
from cycles_animation import validate_animation

def verify_clearance(bird,plants,terrain=forest_ground):
    """Conservative sampled clearance of the flight root, not mesh collision certification."""
    clearance=float("inf")
    for i in range(361):
        (x,y,z),_=position(bird,i/360)
        clearance=min(clearance,z-terrain(x,y))
        if z-terrain(x,y)<1.15:raise ValueError("owl route too close to terrain")
        for model in plants:
            for px,py,pz,h,_ in model["placements"]:
                # Keep the entire root path away from vegetation near wing height.
                if pz-.3<=z<=pz+h+.4:
                    distance=math.hypot(x-px,y-py)
                    exclusion=max(.45,min(1.35,h*.45))+.65
                    if distance<exclusion:raise ValueError("owl route too close to vegetation")
    return clearance

def compose(anim,receipt):
    bird={k:receipt[k] for k in ("asset","sha256","source","license","credit")}
    bird.update(center=[.0,1.8,2.45],radius=[.55,1.1,.12],cycles=1,phase=-1.1,clip="Fly")
    validate_bird(bird)
    scene=anim["scene"]
    # Preserve the original placement recipe except for a conservative flyway.
    removed=0
    for model in scene["vegetation"]:
        retained=[]
        for q in model["placements"]:
            trial={**model,"placements":[q]}
            try:verify_clearance(bird,[trial])
            except ValueError:removed+=1
            else:retained.append(q)
        if not retained:raise ValueError("flight corridor removed entire species")
        model["placements"]=retained
    clearance=verify_clearance(bird,scene["vegetation"])
    scene["fauna"]=bird
    # More readable foreground and cool moonlight; no camera movement.
    scene["camera"]={"position":[-.35,-3.8,1.25],"target":[.12,8.5,1.85]}
    scene["environment"]={"color":[.19,.25,.39],"strength":.30,"sunDirection":[-.32,.38,.84],"sunEnergy":.85,"sunColor":[.70,.82,1.]}
    scene["lights"]=[{"position":[-3,3,5],"power":145},{"position":[3.5,13,5.2],"power":90},{"position":[-.8,-2,2.1],"power":36}]
    return validate_animation(anim),{"removedForFlightCorridor":removed,"sampledRootGroundClearance":clearance,"sampleCount":361,"meshCollisionCertified":False}

def produce(root):
    root=Path(root)
    acquire_maps(root,assets=ASSETS)
    acquire_plants(root/"vegetation",assets=FOREST)
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        folder=Path(tmp)/"owl"
        receipt=acquire_owl(folder)
        for name in ("barn-owl.glb","CREDITS.txt","source-receipt.json"):
            target=root/("owl-source-receipt.json" if name=="source-receipt.json" else name)
            with target.open("xb") as out, (folder/name).open("rb") as src:shutil.copyfileobj(src,out)
    a,report=compose(build(root,frames=72,fps=24,vegetation=True),receipt)
    for name,d in (("living-forest-scene.json",a["scene"]),("living-forest-motion.json",a),("flight-clearance-review.json",report)):
        with (root/name).open("x",encoding="utf-8") as out:json.dump(d,out,separators=(",",":"))
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--output",required=True,type=Path)
    print(json.dumps(produce(p.parse_args().output),indent=2))
