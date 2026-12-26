"""One explicitly selected CC0 Poly Haven diffuse texture, offline review only.

No library crawl, API key, automatic production approval or runtime dependency.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

import cv2 as cv
import numpy as np
from PIL import Image
from review_migration import plain
from safe_runner import require_new_paths

ASSET = 'wood_floor'
API = 'https://api.polyhaven.com/files/wood_floor'
SOURCE = 'https://polyhaven.com/a/wood_floor'
LICENSE = 'https://polyhaven.com/license'
TERMS = 'https://github.com/Poly-Haven/Public-API/blob/master/ToS.md'
CREDIT = 'Poly Haven - Wood Floor, Dimitrios Savva (CC0-1.0)'
AGENT = 'GS-App-Labs-OPSIS/0.7.0 (https://github.com/gs-applabs/Opsis.UI-public; offline scene asset review)'
HOSTS = {'api.polyhaven.com', 'dl.polyhaven.org', 'dl.polyhaven.com'}
MAX = 32 * 1024**2


def checked_url(url):
    p = urlsplit(url)
    if p.scheme != 'https' or p.hostname not in HOSTS or p.username or p.password or p.port not in (None, 443):
        raise ValueError('unapproved Poly Haven download host')
    return url


class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, checked_url(newurl))


def read_remote(url, limit):
    req = Request(checked_url(url), headers={'User-Agent': AGENT})
    with build_opener(SafeRedirect()).open(req, timeout=45) as res:
        checked_url(res.geturl())
        data = res.read(limit+1)
    if not 0 < len(data) <= limit:
        raise ValueError('download byte budget')
    return data


def pick(doc):
    # Provider uses named map labels (not the filename suffix). The v2
    # endpoint also wraps the same map tree in a data envelope.
    if not isinstance(doc, dict):
        raise ValueError('invalid provider metadata')
    if 'data' in doc:
        if doc.get('message') != 'OK' or not isinstance(doc['data'], dict):
            raise ValueError('invalid provider response envelope')
        doc = doc['data']
    names = [k for k in doc if isinstance(k,str) and k.casefold() in ('diff','diffuse')]
    if len(names) != 1:
        raise ValueError('missing or ambiguous diffuse map; available keys: '+', '.join(sorted(doc)[:20]))
    try:
        formats = doc[names[0]]['2k']
        jpg = [k for k in formats if isinstance(k,str) and k.casefold() == 'jpg']
        if len(jpg) != 1:
            raise ValueError('missing or ambiguous 2K JPEG')
        item = formats[jpg[0]]
        url, size, md5 = item['url'], item['size'], item['md5']
    except (KeyError, TypeError) as exc:
        raise ValueError('missing 2K diffuse file metadata') from exc
    checked_url(url)
    if urlsplit(url).hostname == 'api.polyhaven.com' or type(size) is not int or not 0 < size <= MAX:
        raise ValueError('invalid asset download metadata')
    if not isinstance(md5, str) or not re.fullmatch('[a-fA-F0-9]{32}', md5):
        raise ValueError('missing provider checksum')
    return url, size, md5.lower()


def image_check(path):
    with Image.open(path) as im:
        if im.format != 'JPEG' or im.size != (2048, 2048):
            raise ValueError('expected native 2K JPEG diffuse map')
        im.load()
        return im.convert('RGB')


def acquire(output, reader=read_remote):
    output = plain(output)
    require_new_paths((output,))
    if not output.parent.is_dir():
        raise ValueError('existing asset cache parent required')
    if shutil.disk_usage(output.parent).free < MAX*2:
        raise RuntimeError('insufficient asset staging disk')
    raw = reader(API, 1024**2)
    url, size, md5 = pick(json.loads(raw))
    data = reader(url, MAX)
    if len(data) != size or hashlib.md5(data, usedforsecurity=False).hexdigest() != md5:
        raise ValueError('provider asset checksum or size mismatch')
    with TemporaryDirectory(prefix='.opsis-polyhaven-', dir=output.parent) as tmp:
        stage = Path(tmp)/'asset';stage.mkdir()
        path = stage/'wood_floor_diff_2k.jpg';path.write_bytes(data)
        image_check(path)
        doc = {'schema':1,'assetId':ASSET,'source':SOURCE,'license':'CC0-1.0',
               'licenseURL':LICENSE,'apiTerms':TERMS,'credit':CREDIT,'downloadURL':url,
               'providerMD5':md5,'bytes':size,'sha256':hashlib.sha256(data).hexdigest(),
               'apiMetadataSHA256':hashlib.sha256(raw).hexdigest(),
               'rightsReviewed':False,'approved':False,'installerEligible':False}
        (stage/'provider-files.json').write_bytes(raw)
        (stage/'asset-review.json').write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8')
        require_new_paths((output,));stage.rename(output)
    return doc


def load(cache):
    cache = plain(cache)
    path, receipt, metadata = (plain(cache/n) for n in ('wood_floor_diff_2k.jpg','asset-review.json','provider-files.json'))
    if not all(p.is_file() for p in (path, receipt, metadata)) or path.stat().st_size>MAX or receipt.stat().st_size>65536 or metadata.stat().st_size>1024**2:
        raise ValueError('invalid offline source cache')
    doc=json.loads(receipt.read_bytes()); raw=metadata.read_bytes();data=path.read_bytes()
    url,size,md5=pick(json.loads(raw))
    required={'schema':1,'assetId':ASSET,'source':SOURCE,'license':'CC0-1.0','licenseURL':LICENSE,
              'apiTerms':TERMS,'credit':CREDIT,'downloadURL':url,'providerMD5':md5,'bytes':size,
              'sha256':hashlib.sha256(data).hexdigest(),'apiMetadataSHA256':hashlib.sha256(raw).hexdigest(),
              'rightsReviewed':False,'approved':False,'installerEligible':False}
    if doc!=required or len(data)!=size or hashlib.md5(data,usedforsecurity=False).hexdigest()!=md5:
        raise ValueError('offline source digest or provenance mismatch')
    return image_check(path),doc


def floor_tile(texture,w,h):
    """Project the existing authored room floor; diffuse only, no PBR/GI claim."""
    top=round(.68*(h-1))
    yy=np.linspace(0,1,h-top,dtype=np.float32)[:,None]
    xx=np.linspace(-.5,.5,w,dtype=np.float32)[None,:]
    # Near floor shows more grain per pixel; distant planks converge.
    depth=1/(.22+.78*yy)
    u=np.broadcast_to((xx*depth*1.6+.5)*2048,(h-top,w)).copy()
    v=np.broadcast_to((depth*.72)*2048,(h-top,w)).copy()
    tex=cv.remap(np.asarray(texture),u,v,cv.INTER_LINEAR,borderMode=cv.BORDER_WRAP)
    # Match the existing night-interior palette, preserving texture variation.
    factor=np.array([.42,.34,.30],dtype=np.float32)[None,None,:]
    light=.65+.35*np.exp(-((xx+.25)/.45)**2)
    pixels=np.clip(tex.astype(np.float32)*factor*light[...,None]+8,0,255).astype(np.uint8)
    return Image.fromarray(pixels),top


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();print(json.dumps(acquire(a.output),indent=2))
