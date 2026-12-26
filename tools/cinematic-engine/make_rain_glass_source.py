"""Original abstract macro-glass scene; no photography or third-party media."""
import argparse,hashlib,json
from pathlib import Path
from tempfile import TemporaryDirectory
import cv2 as cv
import numpy as np

PROFILES={'fhd':(1920,1080),'uhd':(3840,2160),'diagnostic':(640,360)}


def backdrop(w,h):
    if (w,h) not in PROFILES.values():raise ValueError('unsupported profile')
    yy,xx=np.mgrid[:h,:w].astype(np.float32);x=xx/w;y=yy/h
    base=np.zeros((h,w,3),np.float32)
    base[:]=[.065,.038,.019]
    for cx,cy,sx,sy,color in [(.22,.37,.31,.50,[.32,.19,.035]),(.77,.61,.27,.39,[.045,.15,.39]),(.57,.23,.18,.27,[.20,.065,.09])]:
        a=np.exp(-((x-cx)/sx)**2-((y-cy)/sy)**2)
        base+=a[...,None]*np.array(color,np.float32)
    # Authored, defocused light discs. The glass lenses remain the focus.
    rng=np.random.default_rng(9521)
    palette=np.array([[.80,.58,.17],[.24,.65,.95],[.81,.28,.14],[.55,.39,.91]],np.float32)
    for i in range(35):
        cx=float(rng.uniform(.04,.96));cy=float(rng.uniform(.10,.92));r=float(rng.uniform(.016,.063));
        cx=(.08+.36*cx) if i%2 else (.54+.38*cx)
        col=palette[i%len(palette)]*float(rng.uniform(.22,.72));dist=np.hypot((x-cx)*w/h,y-cy)/r
        disc=np.clip((1.1-dist)*3.2,0,1)*.52+np.exp(-dist*dist*2.7)*.48
        base+=disc[...,None]*col
    vignette=np.clip(1-.48*((x-.5)**2+(y-.5)**2),.55,1)
    return np.rint(np.clip(base*vignette[...,None],0,1)*255).astype(np.uint8)


def make(output,profile):
    from review_migration import plain
    from safe_runner import require_new_paths
    output=plain(output);require_new_paths((output,))
    if profile not in PROFILES or not output.parent.is_dir():raise ValueError('invalid output/profile')
    w,h=PROFILES[profile]
    with TemporaryDirectory(prefix='.opsis-glass-',dir=output.parent) as temp:
        stage=Path(temp)/'source';stage.mkdir()
        def save(name,img):
            p=stage/name
            if not cv.imwrite(str(p),img):raise RuntimeError('image write failed')
            return {'path':name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'license':'Project-original candidate; formal review pending','provenance':'GS App Labs original abstract optical scene, no photographic input'}
        plate=save('light-field.png',backdrop(w,h));mask=save('glass-mask.png',np.full((h,w),255,np.uint8))
        spec={'plate':plate,'renderer_backend':'cpu','layers':[{'mode':'rain_glass','mask':mask,'droplets':{'seed':2519,'count':36,'ior':1.333,'strength':3.5}}],'approved':False,'installerEligible':False}
        p=stage/'rain-glass-lenses-review.json';p.write_text(json.dumps(spec,indent=2)+'\n',encoding='utf-8')
        (stage/'source-review.json').write_text(json.dumps({'artworkKind':'original abstract macro optical scene','photography':False,'externalAssets':False,'profile':profile,'width':w,'height':h,'recipeSHA256':hashlib.sha256(p.read_bytes()).hexdigest(),'physicalFluidCertified':False,'interactiveHostCertified':False,'approved':False,'installerEligible':False},indent=2)+'\n',encoding='utf-8')
        require_new_paths((output,));stage.rename(output)
    return output/'rain-glass-lenses-review.json'

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--profile',choices=PROFILES,required=True)
    a=p.parse_args();print(make(a.output,a.profile))
