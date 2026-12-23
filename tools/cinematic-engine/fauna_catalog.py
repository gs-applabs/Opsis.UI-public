"""Explicit source candidates; technical review is not visual approval."""
HOST="https://vinish-models.pages.dev/"
PAGE="https://vinish.dev/free-3d-models/"
LICENSE="https://creativecommons.org/licenses/by/4.0/"
CATALOG={
    "barn-owl":("birds","Barn Owl","flight",("Fly","Glide"),"Fly"),
    "pigeon":("birds","Pigeon","flight",("Fly","Glide"),"Fly"),
    "white-stork":("water-birds","White Stork","flight",("Fly","Glide"),"Glide"),
    "golden-eagle":("eagles-hawks-and-owls","Golden Eagle","flight",("Fly","Glide"),"Glide"),
    "red-fox":("wolves-and-foxes","Red Fox","ground",("Idle","Walk","Trot","Run","Sit","Bark"),"Walk"),
    "gray-wolf":("wolves-and-foxes","Gray Wolf","ground",("Idle","Walk","Trot","Run","Sit","Bark"),"Trot"),
}
def spec(asset):
    if asset not in CATALOG:raise ValueError("unapproved fauna asset")
    group,name,mode,clips,default=CATALOG[asset]
    credit=f'"{name}" by vinish.dev (https://vinish.dev/free-3d-models/), CC BY 4.0; animated path and framing by GS App Labs.'
    return {"asset":asset,"source":HOST+group+"/"+asset+".glb","page":PAGE+group,"license":LICENSE,"credit":credit,"mode":mode,"clips":clips,"default":default}
