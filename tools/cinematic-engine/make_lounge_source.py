"""Original procedural review artwork for cinematic-15 Luxury Rain Lounge.

Creates a native FHD/QHD/UHD still plate and precisely aligned animation masks.
Review source only: not photorealistic, not a production or rights approval.
The existing PlateScene renderer consumes the generated recipe.
"""
from pathlib import Path
import argparse
import hashlib
import json
import math
import shutil
from tempfile import TemporaryDirectory
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

PROFILES={'fhd':(1920,1080),'qhd':(2560,1440),'uhd':(3840,2160)}
# Independent integer cycle counts retain rainfall cadence without repeating the
# entire window every 7.5 seconds. The common authored period is the full clip.
RAIN_PANES=((.429,.598,3,1519,214),(.609,.778,4,1520,212),(.789,.956,5,1521,214))

def make(output,profile='uhd',material_cache=None):
    if profile not in PROFILES:raise ValueError('unknown source artwork profile')
    from review_migration import plain
    from safe_runner import require_new_paths
    output=plain(output);require_new_paths((output,))
    if not output.parent.is_dir():raise ValueError('existing output parent required')
    if shutil.disk_usage(output.parent).free<256*1024**2:raise RuntimeError('insufficient artwork disk')
    w,h=PROFILES[profile]
    material=None
    if material_cache is not None:
        from polyhaven_review import load
        texture,material=load(material_cache)
    rng=np.random.default_rng(1519)
    # Native-resolution color field; no upscale from a small source image.
    x=np.linspace(0,1,w,dtype=np.float32)[None,:]
    y=np.linspace(0,1,h,dtype=np.float32)[:,None]
    light=np.exp(-((x-.22)/.29)**2-((y-.61)/.42)**2)
    cool=np.exp(-((x-.72)/.37)**2-((y-.28)/.38)**2)
    base=np.empty((h,w,3),np.uint8)
    grain=rng.normal(0,.65,(h,w)).astype(np.float32)
    for c,(b,a,k) in enumerate(((15,54,10),(19,29,25),(24,12,43))):
        base[:,:,c]=np.clip(b+a*light+k*cool+grain,0,255)
    im=Image.fromarray(base);del base,grain,light,cool
    draw=ImageDraw.Draw(im)
    def xy(p):return tuple(round(v*s) for v,s in zip(p,(w-1,h-1)))
    def rect(b,fill,outline=None,width=1):
        draw.rectangle((*xy(b[:2]),*xy(b[2:])),fill=fill,outline=outline,width=max(1,round(width*h/1080)))
    def poly(points,fill):draw.polygon([xy(p) for p in points],fill=fill)
    def line(points,fill,width=1):draw.line([xy(p) for p in points],fill=fill,width=max(1,round(width*h/1080)))
    # Wide city window, three panes, atmospheric skyline and warm indoor frame.
    rect((.42,.09,.965,.68),(19,32,49),(101,75,53),3)
    for i in range(52):
        bx=.432+i*.0101
        roof=.30+.30*float(rng.random())
        bw=.005+.005*float(rng.random())
        rect((bx,roof,bx+bw,.665),(19+i%3*3,27+i%4*3,40+i%5*3))
        for j in range(9):
            wy=roof+.014+j*.029
            if wy<.65 and rng.random()>.45:
                rect((bx+.002,wy,bx+bw-.001,wy+.005),(133,111,75) if i%4==0 else (66,107,139))
    # Backlit wall texture and fireplace stone strata.
    rect((.055,.15,.365,.68),(63,49,43),(105,81,62),2)
    for j in range(30):
        yy=.16+j*.0168
        line([(.058,yy),(.363,yy+.0018)],(76+j%3*5,57+j%4*3,47),1)
    rect((.085,.34,.335,.644),(17,15,17),(151,106,65),3)
    rect((.101,.37,.319,.615),(22,18,18))
    poly([(.101,.615),(.319,.615),(.331,.64),(.088,.64)],(85,59,43))
    # Fireplace logs remain outside most of the animated fire mask.
    for j in range(6):
        x0=.113+j*.032
        line([(x0,.601),(x0+.055,.582)],(67+j*3,43+j*2,28),12)
        line([(x0,.597),(x0+.055,.578)],(97+j*4,61+j*2,34),3)
    # Floor perspective and subtle warm reflection.
    poly([(0,.68),(1,.68),(1,1),(0,1)],(38,33,33))
    if material is None:
        for j in range(1,9):
            yy=.68+.32*(j/8)**1.7
            line([(0,yy),(1,yy)],(53,45,43),1)
        for j in range(-5,9):
            line([(.5+j*.046,.68),(.5+j*.24,1)],(55,43,38),1)
    else:
        from polyhaven_review import floor_tile
        tile,top=floor_tile(texture,w,h)
        im.paste(tile,(0,top))
        draw=ImageDraw.Draw(im)
    poly([(.10,.71),(.75,.71),(.95,.96),(.02,.96)],(52,47,45))
    for j in range(20):
        yy=.72+j*.011
        line([(.10-(yy-.71)*.30,yy),(.75+(yy-.71)*.55,yy)],(64+j%3*3,56,52),1)
    # Low sofa with individual leather cushions, seams and brass legs.
    rect((.49,.55,.88,.755),(54,48,46),(105,83,63),2)
    for j in range(3):
        xx=.503+j*.121
        rect((xx,.558,xx+.114,.674),(72+j*4,63+j*3,58),(112,91,73),2)
        rect((xx,.681,xx+.114,.731),(61+j*3,53+j*2,49),(90,72,61),2)
        line([(xx+.005,.565),(xx+.109,.565)],(128,101,77),1)
    rect((.465,.645,.505,.755),(86,69,55),(114,91,68),2)
    rect((.863,.645,.903,.755),(86,69,55),(114,91,68),2)
    for xx in (.49,.865):
        rect((xx,.755,xx+.009,.784),(153,111,64))
    # Coffee table, brass edge, ceramic cup and subtle glass highlights.
    poly([(.36,.79),(.62,.79),(.72,.86),(.29,.86)],(96,66,43))
    poly([(.36,.798),(.62,.798),(.704,.853),(.304,.853)],(49,39,35))
    for xx in (.34,.67):
        rect((xx,.861,xx+.012,.919),(94,69,43))
    draw.ellipse((*xy((.469,.809)),*xy((.514,.835))),fill=(129,107,83))
    rect((.476,.798,.505,.823),(155,137,109))
    draw.ellipse((*xy((.476,.792)),*xy((.505,.805))),fill=(69,46,31),outline=(179,156,121))
    # Window frame is foreground; precipitation masks never cross it.
    for xx in (.42,.60,.78,.958):
        rect((xx,.09,xx+.007,.68),(84,65,49))
    rect((.42,.675,.965,.687),(105,76,51))
    # Area light baked into the original illustration, not a rendered GI claim.
    glow=Image.new('RGBA',(w,h),(0,0,0,0));gd=ImageDraw.Draw(glow)
    gd.ellipse((*xy((.08,.40)),*xy((.34,.73))),fill=(224,105,34,32))
    im=Image.alpha_composite(im.convert('RGBA'),glow.filter(ImageFilter.GaussianBlur(h*.055))).convert('RGB')
    # Mask excludes foreground furniture, stone and window framing.
    rains=[]
    for left,right,cycles,seed,count in RAIN_PANES:
        rain=Image.new('L',(w,h));rd=ImageDraw.Draw(rain)
        rd.rectangle((*xy((left,.102)),*xy((right,.542))),fill=255)
        rains.append((rain,cycles,seed,count))
    fire=Image.new('L',(w,h));fd=ImageDraw.Draw(fire)
    fd.rounded_rectangle((*xy((.112,.390)),*xy((.308,.604))),radius=round(h*.011),fill=255)
    fire=fire.filter(ImageFilter.GaussianBlur(h*.004))
    with TemporaryDirectory(prefix='.lounge-source-',dir=output.parent) as tmp:
        stage=Path(tmp)/'source';stage.mkdir()
        def save(image,name):
            path=stage/name;image.save(path,format='PNG',compress_level=6)
            return {'path':name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                    'license':'Project-original candidate; formal rights review pending',
                    'provenance':'GS App Labs R194 original procedural illustration and authored mask source'}
        plate=save(im,'lounge.png');fire_ref=save(fire,'fire-mask.png')
        if material is not None:
            plate['license']='Project-original review composite incorporating CC0-1.0 diffuse material; formal review pending'
            plate['provenance']+='; '+material['credit']+'; source SHA256 '+material['sha256']
            (stage/'material-source-review.json').write_text(json.dumps(material,indent=2)+'\n',encoding='utf-8')
        rain_layers=[{'mode':'natural_phenomenon','kind':'rain',
                      'mask':save(mask,f'rain-mask-{i+1}.png'),
                      'phenomenon':{'seed':seed,'cycles':cycles,'opacity':.55,'count':count,'wind':.19}}
                     for i,(mask,cycles,seed,count) in enumerate(rains)]
        spec={'plate':plate,'renderer_backend':'cpu','layers':[*rain_layers,
            {'mode':'combustion','mask':fire_ref,'reaction_model':'authored','style':'campfire',
             'fire_optics':'exact','seed':1519,'grid_shape':[12,16,16],'simulation_frames':48,'opacity':.8}],
             'approved':False,'installerEligible':False}
        recipe=stage/'lounge-review.json'
        recipe.write_text(json.dumps(spec,indent=2)+'\n',encoding='utf-8')
        receipt={'sceneId':'cinematic-15','profile':profile,'width':w,'height':h,
                 'intendedDurationSeconds':30,'intendedFPS':60,'recipeSHA256':hashlib.sha256(recipe.read_bytes()).hexdigest(),
                 'rightsReviewed':False,'approved':False,'productionEligible':False,'installerEligible':False,
                 'artworkKind':'original procedural illustration; not photographic',
                 'rainPaneCycles':[p[2] for p in RAIN_PANES],
                 'rainPaneSeeds':[p[3] for p in RAIN_PANES],
                 **({'materialSource':material,'materialUse':'perspective-mapped floor diffuse only'} if material else {})}
        (stage/'source-review.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
        require_new_paths((output,));stage.rename(output)
    return output/'lounge-review.json'

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--profile',choices=PROFILES,default='uhd')
    p.add_argument('--material-cache',type=Path,help='verified offline Poly Haven floor review cache')
    a=p.parse_args();print(make(a.output,a.profile,a.material_cache))
