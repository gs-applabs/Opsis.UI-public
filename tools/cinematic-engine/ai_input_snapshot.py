"""Bounded immutable image bytes and provenance for offline inference."""
import hashlib,io
from pathlib import Path
from PIL import Image

MAX_BYTES=64*1024**2

def snapshot(path):
    p=Path(path)
    if p.is_symlink() or not p.is_file():raise ValueError('regular source image required')
    with p.open('rb') as f:raw=f.read(MAX_BYTES+1)
    if not 0<len(raw)<=MAX_BYTES:raise ValueError('source image byte budget')
    with Image.open(io.BytesIO(raw)) as im:
        if im.format not in ('PNG','WEBP','JPEG') or im.mode not in ('RGB','RGBA','L') or getattr(im,'n_frames',1)!=1:raise ValueError('unsupported static image')
        w,h=im.size
        if not 1<=w<=3840 or not 1<=h<=2160 or w*h>8294400:raise ValueError('image budget exceeded')
        rgb=im.convert('RGB')
    return rgb,hashlib.sha256(raw).hexdigest()
