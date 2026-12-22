"""Living Worlds photographic feasibility sources, not new runtime or approved packs.

Use explicitly selected released CC0 Poly Haven panoramas and the existing
PlateScene layers. A perspective projection is not native 4K capture detail.
Network access is authoring-only; an existing cache is validated offline.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import cv2 as cv
import numpy as np
from PIL import Image

from polyhaven_review import checked_url, read_remote, LICENSE, TERMS
from review_migration import plain
from safe_runner import require_new_paths

# Explicit artist, source, initial camera and distinct motion intent.
SOURCES = {
    'rain-on-glass': ('modern_buildings_night','Greg Zaal',65.,-4.,'rain'),
    'alpine-meadow': ('alps_field','Andreas Mischok',110.,-6.,'grass'),
    'winter-snow': ('snowy_field','Andreas Mischok',35.,-5.,'snow'),
}
PROFILES = {'fhd':(1920,1080),'uhd':(3840,2160)}
MAX = 80*1024**2


def sha(data):
    return hashlib.sha256(data).hexdigest()


def select_panorama(doc):
    if not isinstance(doc,dict):
        raise ValueError('invalid panorama metadata')
    if 'data' in doc:
        if doc.get('message')!='OK' or not isinstance(doc['data'],dict):
            raise ValueError('invalid panorama response envelope')
        doc=doc['data']
    names=[k for k in doc if isinstance(k,str) and k.casefold()=='tonemapped']
    if len(names)!=1:
        raise ValueError('missing or ambiguous tonemapped panorama; keys: '+', '.join(sorted(doc)[:20]))
    item=doc[names[0]]
    if not isinstance(item,dict) or not {'url','size','md5'}<=set(item):
        raise ValueError('invalid panorama file metadata')
    url,size,md5=item['url'],item['size'],item['md5']
    checked_url(url)
    if (urlsplit(url).hostname=='api.polyhaven.com' or type(size) is not int or
            not 0<size<=MAX or not isinstance(md5,str) or not re.fullmatch('[a-fA-F0-9]{32}',md5)):
        raise ValueError('invalid panorama download metadata')
    return url,size,md5.lower()


def open_panorama(path):
    with Image.open(path) as im:
        w,h=im.size
        if im.format!='JPEG' or not 6000<=w<=10000 or abs(w-2*h)>2 or w*h>50_000_000:
            raise ValueError('expected bounded 8K-class equirectangular JPEG')
        im.load()
        return im.convert('RGB')


def receipt(scene,raw,data):
    asset,artist,*_=SOURCES[scene]
    url,size,md5=select_panorama(json.loads(raw))
    if len(data)!=size or hashlib.md5(data,usedforsecurity=False).hexdigest()!=md5:
        raise ValueError('panorama provider checksum or size mismatch')
    return {'schema':1,'sceneId':scene,'assetId':asset,'author':artist,
            'source':'https://polyhaven.com/a/'+asset,'license':'CC0-1.0',
            'licenseURL':LICENSE,'apiTerms':TERMS,'downloadURL':url,
            'providerMD5':md5,'bytes':size,'sha256':sha(data),'apiMetadataSHA256':sha(raw),
            'rightsReviewed':False,'approved':False,'installerEligible':False}


def acquire(scene,output,reader=read_remote):
    if scene not in SOURCES:raise ValueError('unknown scene')
    output=plain(output);require_new_paths((output,))
    if not output.parent.is_dir():raise ValueError('existing cache parent required')
    if shutil.disk_usage(output.parent).free<MAX*3:raise RuntimeError('cache disk budget')
    raw=reader('https://api.polyhaven.com/files/'+SOURCES[scene][0],1024**2)
    url,_,_=select_panorama(json.loads(raw));data=reader(url,MAX)
    doc=receipt(scene,raw,data)
    with TemporaryDirectory(prefix='.opsis-world-source-',dir=output.parent) as tmp:
        stage=Path(tmp)/'cache';stage.mkdir()
        (stage/'panorama.jpg').write_bytes(data);open_panorama(stage/'panorama.jpg')
        (stage/'provider-files.json').write_bytes(raw)
        (stage/'asset-review.json').write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8')
        require_new_paths((output,));stage.rename(output)
    return doc


def load(scene,cache):
    cache=plain(cache)
    paths=[plain(cache/n) for n in ('panorama.jpg','provider-files.json','asset-review.json')]
    if any(not p.is_file() for p in paths) or any(p.stat().st_size>limit for p,limit in zip(paths,(MAX,1024**2,65536))):
        raise ValueError('invalid panorama cache')
    image,raw,meta=paths
    doc=receipt(scene,raw.read_bytes(),image.read_bytes())
    if json.loads(meta.read_bytes())!=doc:raise ValueError('panorama cache provenance mismatch')
    return open_panorama(image),doc


def project(panorama,w,h,yaw,pitch,hfov=100.):
    """Pinhole projection from a spherical photograph, with no generative fill."""
    if not (32<=w<=3840 and 32<=h<=2160 and 50<=hfov<=120 and -80<=pitch<=80):
        raise ValueError('invalid projection profile')
    src=np.asarray(panorama.convert('RGB'));sh,sw=src.shape[:2]
    tan=math.tan(math.radians(hfov)*.5)
    x=np.linspace(-tan,tan,w,dtype=np.float32)[None,:]
    y=np.linspace(tan*h/w,-tan*h/w,h,dtype=np.float32)[:,None]
    p=math.radians(pitch)
    yy=y*math.cos(p)+math.sin(p)
    zz=math.cos(p)-y*math.sin(p)
    lon=np.arctan2(x,zz)+math.radians(yaw)
    lat=np.arctan2(yy,np.sqrt(x*x+zz*zz))
    mx=((lon/(2*np.pi)+.5)%1*sw).astype(np.float32)
    my=np.clip((.5-lat/np.pi)*(sh-1),0,sh-1).astype(np.float32)
    return cv.remap(src,mx,my,cv.INTER_LINEAR,borderMode=cv.BORDER_WRAP)


def layer_masks(rgb,kind):
    h,w=rgb.shape[:2]
    xx=np.linspace(0,1,w,dtype=np.float32)[None,:]
    yy=np.linspace(0,1,h,dtype=np.float32)[:,None]
    if kind=='grass':
        # Review-only color-selected foreground foliage; not segmentation truth.
        r,g,b=rgb.astype(np.float32).transpose(2,0,1)
        green=np.clip((g-np.maximum(r,b)-3)/30,0,1)
        gate=np.clip((yy-.55)/.18,0,1)*np.clip((.99-yy)/.08,0,1)
        mask=cv.GaussianBlur(green*gate,(0,0),max(1,h*.002))
        mask=np.uint8(np.clip(mask,0,1)*255)
        if np.count_nonzero(mask)<w*h*.008:raise ValueError('initial camera has insufficient foreground foliage; review camera before rendering')
        return [('grass',mask,{'mode':'motion_fields','cycles':1,'second_half_scale':.65,
                              'flow_top':[.003,0.],'flow_bottom':[.012,-.003]})]
    # Two spatially feathered precipitation layers with co-prime periods.
    # No false claim of fluid-on-glass or calibrated snowfall.
    edge=np.clip(np.minimum(xx,1-xx)*28,0,1)*np.clip(np.minimum(yy,1-yy)*28,0,1)
    first=np.broadcast_to(edge*np.clip((.64-xx)/.24,0,1),(h,w))
    second=np.broadcast_to(edge*np.clip((xx-.36)/.24,0,1),(h,w))
    return [(kind+'-a',np.uint8(first*255),{'mode':'natural_phenomenon','kind':kind,
             'phenomenon':{'cycles':3,'seed':4721,'count':320,'wind':.14,'opacity':.50}}),
            (kind+'-b',np.uint8(second*255),{'mode':'natural_phenomenon','kind':kind,
             'phenomenon':{'cycles':4,'seed':4722,'count':300,'wind':.08,'opacity':.42}})]


def make(scene,cache,output,profile,variant='original'):
    if scene not in SOURCES or profile not in PROFILES:raise ValueError('unknown source or profile')
    output=plain(output);require_new_paths((output,))
    if not output.parent.is_dir():raise ValueError('existing output parent required')
    if variant not in ('original','gust-v2') or (variant=='gust-v2' and scene!='alpine-meadow'):
        raise ValueError('unsupported scene variant')
    pano,source=load(scene,cache);w,h=PROFILES[profile]
    _,_,yaw,pitch,kind=SOURCES[scene]
    hfov=100.
    if variant=='gust-v2':
        from alpine_gust import CAMERA,gust_layers
        yaw,pitch,hfov=CAMERA
    rgb=project(pano,w,h,yaw,pitch,hfov)
    authored_layers=gust_layers(rgb) if variant=='gust-v2' else layer_masks(rgb,kind)
    # First camera is review-only; preserve actual source identity in every plate.
    with TemporaryDirectory(prefix='.opsis-world-plate-',dir=output.parent) as tmp:
        stage=Path(tmp)/'source';stage.mkdir()
        def save(name,img,provenance,license):
            p=stage/name;Image.fromarray(img).save(p,format='PNG')
            return {'path':name,'sha256':sha(p.read_bytes()),'provenance':provenance,'license':license}
        plate=save('plate.png',rgb,source['source']+'; '+source['author']+'; '+source['sha256'],'CC0-1.0 source; project perspective composition; review pending')
        layers=[]
        for name,mask,settings in authored_layers:
            layers.append({**settings,'mask':save(name+'.png',mask,'GS App Labs authored review mask','Project source terms; review pending')})
        recipe={'plate':plate,'renderer_backend':'cpu','layers':layers,'approved':False,'installerEligible':False}
        rp=stage/(scene+'-review.json');rp.write_text(json.dumps(recipe,indent=2)+'\n',encoding='utf-8')
        doc={'schema':1,'sceneId':scene,'profile':profile,'width':w,'height':h,
             'source':source,'panoramaWidth':pano.width,'panoramaHeight':pano.height,
             'horizontalFOVDegrees':hfov,'yawDegrees':yaw,'pitchDegrees':pitch,
             **({'variant':variant,'motionDesign':'three disjoint independently phased foreground gust zones'} if variant!='original' else {}),
             'projectedSourceDetailNotNative4K':True,'motionKind':kind,'recipeSHA256':sha(rp.read_bytes()),
             'approved':False,'installerEligible':False,'productionEligible':False,'interactiveCertified':False}
        (stage/'source-review.json').write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8')
        require_new_paths((output,));stage.rename(output)
    return output/rp.name


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--scene',required=True,choices=SOURCES)
    p.add_argument('--cache',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--profile',choices=PROFILES,required=True)
    p.add_argument('--variant',choices=('original','gust-v2'),default='original')
    p.add_argument('--acquire',action='store_true',help='allow one selected source download if cache absent')
    a=p.parse_args()
    if a.acquire and not a.cache.exists():acquire(a.scene,a.cache)
    print(make(a.scene,a.cache,a.output,a.profile,a.variant))
