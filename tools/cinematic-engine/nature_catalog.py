"""Curated nature catalogue: acquisition candidates, not approved for shipping."""
CATALOG={
    "pine_sapling_small":{"kind":"tree","biomes":["pine_woodland"],"height":[1.2,3.8],"wind":0.012},
    "fern_02":{"kind":"fern","biomes":["pine_woodland","temperate_forest"],"height":[.25,.68],"wind":.045},
    "grass_medium_01":{"kind":"grass","biomes":["pine_woodland","meadow"],"height":[.12,.38],"wind":.13},
    "dandelion_01":{"kind":"flower","biomes":["meadow","pine_woodland_edge"],"height":[.12,.28],"wind":.075},
    "scots_pine_v1":{"kind":"tree","biomes":["pine_woodland"],"height":[12.,18.],"wind":0.0},
    "pine_roots":{"kind":"roots","biomes":["pine_woodland"],"height":[.15,.35],"wind":0.0},
    "shrub_01":{"kind":"shrub","biomes":["temperate_forest","woodland_edge"],"height":[.45,1.3],"wind":.025},
}
BASE=("pine_sapling_small","fern_02")
WOODLAND=BASE+("grass_medium_01","dandelion_01")
FOREST=WOODLAND+("pine_roots",)
MATURE_FOREST=FOREST+("scots_pine_v1",)
SETS=(BASE,WOODLAND,FOREST,MATURE_FOREST)
PLACEMENT_LIMITS={"grass_medium_01":256}
FAUNA_REVIEW={"pigeon":{"source":"https://sketchfab.com/3d-models/animated-bird-pigeon-797d27b68af3453e865149435df6aa30","credit":"dudecon","licenseReview":"CC Attribution displayed; creator also states public domain; resolve before acquisition","state":"candidate_only","clips":["glide","flap","idle","takeoff","land"]}}

def wind_weight(z):
    """Fixed root zone, C1-continuous transition."""
    q=max(0.,min(1.,(z-.12)/.88))
    return q*q*(3.-2.*q)

# Source inventory verified in native artifact 17635204190.
VARIANT_COUNTS={"pine_sapling_small":3,"fern_02":4,"grass_medium_01":17,"dandelion_01":5}

def variant_names(asset,names):
    names=sorted(names)
    if asset=="pine_roots":
        if not 1<=len(names)<=8 or len(set(names))!=len(names) or any(not name.startswith(asset) for name in names):raise ValueError("unexpected root mesh inventory")
        return names
    if len(names)!=VARIANT_COUNTS[asset] or len(set(names))!=len(names) or any(not name.startswith(asset+"_") for name in names):
        raise ValueError("unexpected source variant inventory: "+asset)
    return names

def foliage_vertices(polygons):
    """Only vertices exclusive to the twig material; never shared bark vertices."""
    leaf=set();wood=set()
    for material,vertices in polygons:
        if material=="pine_sapling_small_twig":leaf.update(vertices)
        elif material=="pine_sapling_small_bark":wood.update(vertices)
        else:raise ValueError("unverified tree material mask: "+material)
    if not leaf or not wood:raise ValueError("missing foliage or bark mask")
    return leaf-wood

def variant_index(x,y,ordinal,count):
    return (int(round(x*101))*73856093 ^ int(round(y*101))*19349663 ^ ordinal*83492791)%count

# 3 phase groups for light groundcover; no copies of heavy tree source geometry.
def phase_group(x,y):
    import math
    return (math.floor((x+.38*y)/1.9)+math.floor(y/3.1))%3

def phase_angle(group):
    if type(group) is not int or not 0<=group<3:raise ValueError("wind phase group")
    return group*2.0943951023931953
