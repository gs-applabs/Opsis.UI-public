"""Firefly Hollow native 3D review. Real scanned bark/ground maps, original
bounded editable woodland meshes and emissive particles, not photo plates.
This is a geometry/material feasibility candidate, not final artwork.
"""
import argparse,json,math,random
from pathlib import Path
from canyon_scanned_scene import acquire,grid,material,obj
from cycles_animation import validate_animation
from nature_catalog import CATALOG,WOODLAND,FOREST,MATURE_FOREST

ASSETS=("pine_bark","forrest_ground_01")
TAU=2*math.pi

def ground(x,y):
    return .13*math.sin(x*.81+y*.33)+.09*math.sin(y*1.23)+.035*math.sin(3*x+y*2)

def forest_ground(x,y):
    # Rising banks and a winding central trail hide the finite terrain horizon.
    trail=.58*math.sin(y*.19);edge=min(1.,abs(x-trail)/4.3)
    return ground(x,y)+.48*edge*edge+.7*math.exp(-((y-28)/8)**2)+.18*math.sin(y*.28)*edge

def merge(meshes):
    vertices=[];faces=[];uv=[]
    for v,f,t in meshes:
        offset=len(vertices)
        vertices.extend(v);uv.extend(t)
        faces.extend([[offset+i for i in tri] for tri in f])
    return vertices,faces,uv

def tube(start,end,r0,r1,seed,rings=12,sides=12):
    # A bent, tapering, non-circular trunk/branch. Frame is aligned to its
    # axis; duplicate seam vertices preserve continuous photographic UVs.
    dx,dy,dz=(end[i]-start[i] for i in range(3))
    length=math.sqrt(dx*dx+dy*dy+dz*dz)
    a=(dx/length,dy/length,dz/length)
    ref=(0,0,1) if abs(a[2])<.9 else (0,1,0)
    cross=lambda p,q:(p[1]*q[2]-p[2]*q[1],p[2]*q[0]-p[0]*q[2],p[0]*q[1]-p[1]*q[0])
    x=cross(ref,a);norm=math.sqrt(sum(v*v for v in x));x=tuple(v/norm for v in x);y=cross(a,x)
    def position(u,t):
        phi=TAU*u
        bend=.075*length*math.sin(math.pi*t)*math.sin(seed)
        r=(r0*(1-t)+r1*t)*(1+.09*math.sin(5*phi+seed)+.045*math.sin(9*phi+t*8+seed))
        return tuple(start[i]+a[i]*length*t+x[i]*(r*math.cos(phi)+bend)+y[i]*r*math.sin(phi) for i in range(3))
    return grid(sides,rings,position,lambda u,t:(u*max(.5,TAU*r0/.9),t*length/1.8))

def woodland():
    rng=random.Random(23122026)
    meshes=[]
    # Irregular spacing outside the open clearing. No repeating screen tiles.
    for row in range(5):
        for side in (-1,1):
            for col in range(2):
                yy=1.5+row*4.6+rng.uniform(-.7,.7)
                xx=side*(2.5+col*3.1+rng.uniform(-.7,.7)+.4*math.sin(yy*.35))
                zz=ground(xx,yy)-.08
                height=rng.uniform(6.8,11.8);r=rng.uniform(.15,.43);seed=rng.random()*TAU
                tip=(xx+rng.uniform(-.5,.5),yy+rng.uniform(-.4,.4),zz+height)
                meshes.append(tube((xx,yy,zz),tip,r,.048,seed,rings=20,sides=14))
                # Several separate branches and tapered root sections.
                for k in range(4):
                    phi=seed+k*2.399
                    z=zz+height*(.45+.12*k)
                    p=(xx+(tip[0]-xx)*(.45+.12*k),yy,z)
                    end=(p[0]+math.cos(phi)*(1.35+.4*k),p[1]+math.sin(phi)*(1.35+.4*k),z+.65+.2*k)
                    meshes.append(tube(p,end,r*.26,.012,seed+k,rings=5,sides=8))
                for k in range(3):
                    phi=seed+k*TAU/3;rx=xx+math.cos(phi)*r*3.4;ry=yy+math.sin(phi)*r*3.4
                    meshes.append(tube((xx,yy,zz+r*.7),(rx,ry,ground(rx,ry)-.035),r*.44,.018,seed+k,rings=5,sides=8))
    return merge(meshes)

def firefly(radius,pos,brightness):
    # Rounded native emitter: subdivide an octahedron twice, then project onto a sphere.
    v=[[1,0,0],[-1,0,0],[0,1,0],[0,-1,0],[0,0,1],[0,0,-1]]
    faces=[[0,2,4],[2,1,4],[1,3,4],[3,0,4],[2,0,5],[1,2,5],[3,1,5],[0,3,5]]
    for _ in range(2):
        cache={};sub=[]
        def middle(a,b):
            key=tuple(sorted((a,b)))
            if key not in cache:
                q=[v[a][i]+v[b][i] for i in range(3)];n=math.sqrt(sum(x*x for x in q))
                cache[key]=len(v);v.append([x/n for x in q])
            return cache[key]
        for a,b,c in faces:
            ab,bc,ca=middle(a,b),middle(b,c),middle(c,a)
            sub.extend([[a,ab,ca],[ab,b,bc],[ca,bc,c],[ab,bc,ca]])
        faces=sub
    mesh=([[radius*x for x in q] for q in v],faces,[[0,0]]*len(v))
    d=obj(mesh);d["position"]=list(pos);d["color"]=[.82,1.,.28];d["emission"]=brightness
    return d

def build(root,frames=12,fps=12,vegetation=False):
    root=Path(root)
    models=json.loads((root/"vegetation"/"receipt.json").read_text())["models"] if vegetation else []
    mature=tuple(m["asset"] for m in models)==MATURE_FOREST
    forest=mature or len(models)==len(FOREST)
    terrain=forest_ground if forest else ground
    def floor(u,v):
        x=-14+28*u if forest else -10+20*u;y=-6+44*v if forest else -6+34*v
        return x,y,terrain(x,y)
    objects=[obj(grid(96 if forest else 70,100 if forest else 80,floor,lambda u,v:(u*(14 if forest else 10),v*(22 if forest else 17))),material(root,ASSETS[1])),
             obj(woodland(),material(root,ASSETS[0]))]
    tracks=[];rng=random.Random(20261223)
    for i in range(14):
        y=rng.uniform(-1,15);x=rng.uniform(-2.2,2.2);z=terrain(x,y)+rng.uniform(.32,1.9)
        objects.append(firefly(rng.uniform(.004,.012),(x,y,z),rng.uniform(2.5,6.5)))
        tracks.append({"object":len(objects)-1,"cycles":1+i%3,"translation":[0,0,0],"rotationAxes":[0,0,0],
                       "orbit":{"radius":[rng.uniform(.07,.24),rng.uniform(.12,.45),rng.uniform(.04,.13)],"phase":rng.uniform(0,TAU)}})
    scene={"camera":{"position":[-.25,-4.8,1.65],"target":[.25,12,2.0]},"objects":objects,
           "lights":[{"position":[-3,3,5],"power":65},{"position":[2,9,3.8],"power":28}],
           "environment":{"color":[.17,.25,.43],"strength":.20,"sunDirection":[-.32,.38,.84],"sunEnergy":.24,"sunColor":[.53,.68,1.]}}
    if vegetation:
        # Keep particle indices stable; replace procedural trunks with real instanced trees.
        objects.pop(1)
        for track in tracks:track["object"]-=1
        rng=random.Random(761)
        trees=[];ferns=[]
        for row in range(9):
            for side in (-1,1):
                for col in range(2):
                    y=1+row*3.0+rng.uniform(-.75,.75);x=side*(2.8+col*3.5+rng.uniform(-.8,.8))
                    trees.append([x,y,ground(x,y)-.06,rng.uniform(5.5,9.5),rng.uniform(0,TAU)])
        for i in range(46):
            y=rng.uniform(-2,24);x=rng.choice((-1,1))*rng.uniform(1.7,7.8)
            ferns.append([x,y,ground(x,y)-.025,rng.uniform(.25,.68),rng.uniform(0,TAU)])
        models[0]["placements"]=trees;models[1]["placements"]=ferns
        models[0]["wind"]=CATALOG["pine_sapling_small"]["wind"]
        models[1]["wind"]=CATALOG["fern_02"]["wind"]
        if len(models)>2:
            for q in trees:q[3]=rng.uniform(*CATALOG["pine_sapling_small"]["height"])
            for m,amount in zip(models[2:],(112,38)):
                spec=CATALOG[m["asset"]];placements=[]
                for i in range(amount):
                    y=rng.uniform(-3.2,20);x=rng.choice((-1,1))*rng.uniform(1.0,6.8)
                    placements.append([x,y,ground(x,y)-.015,rng.uniform(*spec["height"]),rng.uniform(0,TAU)])
                m["placements"]=placements;m["wind"]=spec["wind"]
        if forest:
            def scatter(amount,lo,hi,y0,y1,heights,min_distance,seed):
                gen=random.Random(seed);out=[]
                for _ in range(amount*160):
                    y=gen.uniform(y0,y1);side=gen.choice((-1,1))
                    x=.58*math.sin(y*.19)+side*gen.uniform(lo,hi)
                    if any((x-q[0])**2+(y-q[1])**2<min_distance**2 for q in out):continue
                    out.append([x,y,terrain(x,y)-.025,gen.uniform(*heights),gen.uniform(0,TAU)])
                    if len(out)==amount:break
                if len(out)!=amount:raise RuntimeError("unable to fill bounded forest scatter")
                return out
            # Keep genuine sapling scale and fill depth with offset background vegetation.
            trees=scatter(76,1.9,10.8,-1,35,(1.2,3.8),1.25,811)
            ferns=scatter(92,1.05,9,-2.8,28,(.25,.68),.34,812)
            grass=scatter(240,.8,8.5,-3.3,25,(.12,.38),.22,813)
            flowers=scatter(52,1.05,6.8,-2.8,19,(.12,.28),.25,814)
            roots=scatter(14,1.45,7.5,-2,18,(.15,.35),.85,815)
            for m,positions in zip(models,(trees,ferns,grass,flowers,roots)):
                m["placements"]=positions;m["wind"]=CATALOG[m["asset"]]["wind"]
        if mature:
            # Mature canopy and saplings coexist; no upscaling saplings into adult trees.
            mature_trees=scatter(24,3.8,11.5,-1,35,(12.,18.),3.8,816)
            models[-1]["placements"]=mature_trees;models[-1]["wind"]=0.
            # Recompose the same trail under the taller canopy.
        scene["vegetation"]=models
        scene["camera"]={"position":[-.25,-3.8,1.05],"target":[.15,10,1.0]}
        scene["environment"]={"color":[.32,.42,.61],"strength":.42,"sunDirection":[-.32,.38,.84],"sunEnergy":.65,"sunColor":[.65,.78,1.]}
        scene["lights"]=[{"position":[-3,3,5],"power":105},{"position":[2,9,3.8],"power":58},{"position":[-.8,-2,2.1],"power":18}]
        if forest:
            scene["camera"]={"position":[-.35,-3.8,1.05],"target":[.35,12,.9]}
            scene["environment"]={"color":[.22,.29,.45],"strength":.29,"sunDirection":[-.32,.38,.84],"sunEnergy":.7,"sunColor":[.64,.77,1.]}
            scene["lights"]=[{"position":[-2.8,4,5],"power":130},{"position":[3.5,13,5.2],"power":90},{"position":[-.8,-2,2.1],"power":28}]
    return validate_animation({"scene":scene,"frames":frames,"fps":fps,"tracks":tracks})

def write_recipes(root,vegetation=False):
    root=Path(root);a=build(root,frames=36 if vegetation else 12,vegetation=vegetation)
    for name,doc in (("firefly-scene.json",a["scene"]),("firefly-motion.json",a)):
        with (root/name).open("x",encoding="utf-8") as f:json.dump(doc,f,separators=(",",":"))
    return a

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--output",required=True,type=Path);p.add_argument("--vegetation",action="store_true");p.add_argument("--living-nature",action="store_true");p.add_argument("--dense-forest",action="store_true");p.add_argument("--mature-forest",action="store_true");a=p.parse_args()
    acquire(a.output,assets=ASSETS)
    if a.vegetation or a.living_nature or a.dense_forest or a.mature_forest:
        from vegetation_models import acquire as acquire_models
        from nature_catalog import BASE
        acquire_models(a.output/"vegetation",assets=MATURE_FOREST if a.mature_forest else FOREST if a.dense_forest else WOODLAND if a.living_nature else BASE)
    write_recipes(a.output,a.vegetation or a.living_nature or a.dense_forest or a.mature_forest)
