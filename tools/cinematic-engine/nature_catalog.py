"""Curated nature catalogue: acquisition candidates, not approved for shipping."""
CATALOG={
    "pine_sapling_small":{"kind":"tree","biomes":["pine_woodland"],"height":[1.2,3.8],"wind":0.0},
    "fern_02":{"kind":"fern","biomes":["pine_woodland","temperate_forest"],"height":[.25,.68],"wind":.045},
    "grass_medium_01":{"kind":"grass","biomes":["pine_woodland","meadow"],"height":[.12,.38],"wind":.13},
    "dandelion_01":{"kind":"flower","biomes":["meadow","pine_woodland_edge"],"height":[.12,.28],"wind":.075},
    "shrub_01":{"kind":"shrub","biomes":["temperate_forest","woodland_edge"],"height":[.45,1.3],"wind":.025},
}
BASE=("pine_sapling_small","fern_02")
WOODLAND=BASE+("grass_medium_01","dandelion_01")
SETS=(BASE,WOODLAND)
FAUNA_REVIEW={"pigeon":{"source":"https://sketchfab.com/3d-models/animated-bird-pigeon-797d27b68af3453e865149435df6aa30","credit":"dudecon","licenseReview":"CC Attribution displayed; creator also states public domain; resolve before acquisition","state":"candidate_only","clips":["glide","flap","idle","takeoff","land"]}}

def wind_weight(z):
    """Fixed root zone, C1-continuous transition."""
    q=max(0.,min(1.,(z-.12)/.88))
    return q*q*(3.-2.*q)
