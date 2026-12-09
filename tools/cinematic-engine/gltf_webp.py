"""Bounded embedded EXT_texture_webp source selection for glTF 2.0."""
import struct
import numpy as np
import cv2 as cv

MAX_PIXELS=4096*4096
MAX_BYTES=32*1024*1024

def embedded_texture_source(doc, texture):
    images=doc.get('images',[])
    ext=texture.get('extensions',{})
    if not isinstance(ext,dict) or set(ext)-{'EXT_texture_webp'}:
        raise ValueError('unsupported texture source extension')
    webp='EXT_texture_webp' in ext
    if webp:
        spec=ext['EXT_texture_webp']
        if not isinstance(spec,dict) or set(spec)-{'source','extras','extensions'} or spec.get('extensions'):
            raise ValueError('invalid EXT_texture_webp')
        index=spec.get('source')
    else:
        index=texture.get('source')
    if type(index) is not int or not 0<=index<len(images):
        raise ValueError('invalid texture source index')
    image=images[index]
    if webp and (image.get('mimeType')!='image/webp' or 'uri' in image or 'bufferView' not in image):
        raise ValueError('EXT_texture_webp requires embedded image/webp')
    return index,webp

def decode_embedded_webp(raw):
    # Pillow reads dimensions without full decompression; reject oversized or animated input.
    from PIL import Image
    from io import BytesIO
    if not 12<=len(raw)<=MAX_BYTES or raw[:4]!=b'RIFF' or raw[8:12]!=b'WEBP' or struct.unpack_from('<I',raw,4)[0]+8!=len(raw):
        raise ValueError('invalid WebP container')
    with Image.open(BytesIO(raw)) as im:
        if im.format!='WEBP' or getattr(im,'is_animated',False) or min(im.size)<1 or max(im.size)>4096 or im.width*im.height>MAX_PIXELS:
            raise ValueError('unsupported WebP dimensions or animation')
        dimensions=im.size
    decoded=cv.imdecode(np.frombuffer(raw,np.uint8),cv.IMREAD_UNCHANGED)
    if decoded is None or decoded.ndim!=3 or decoded.dtype!=np.uint8 or decoded.shape[2] not in (3,4) or decoded.shape[:2]!=dimensions[::-1]:
        raise ValueError('invalid WebP pixels')
    return decoded
