"""Admission and bounded decoding of embedded glTF image payloads.

Only PNG/JPEG and the existing explicit EXT_texture_webp path are supported.
No external image retrieval or implicit codec fallback.
"""
from io import BytesIO
import numpy as np
import cv2 as cv
from PIL import Image, UnidentifiedImageError
from gltf_webp import MAX_BYTES, MAX_PIXELS, decode_embedded_webp

MAX_CACHE_BYTES = 256 * 1024**2
FORMATS = {'image/png': 'PNG', 'image/jpeg': 'JPEG', 'image/webp': 'WEBP'}


def decode_texture(raw, mime, webp, cache_bytes):
    if type(cache_bytes) is not int or not 0 <= cache_bytes <= MAX_CACHE_BYTES:
        raise ValueError('invalid texture cache accounting')
    if not 0 < len(raw) <= MAX_BYTES or mime not in FORMATS or (mime == 'image/webp') != webp:
        raise ValueError('unsupported image MIME or compressed byte budget')
    try:
        # Inspect the header before allocating a decoded pixel array.
        with Image.open(BytesIO(raw)) as im:
            w, h = im.size
            if (im.format != FORMATS[mime] or getattr(im, 'is_animated', False)
                or min(w,h)<1 or max(w,h)>4096 or w*h>MAX_PIXELS):
                raise ValueError('embedded image format, dimensions or animation unsupported')
            if cache_bytes + w*h*16 > MAX_CACHE_BYTES:
                raise ValueError('decoded image cache exceeds 256 MiB')
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError('invalid embedded image header') from exc
    decoded = decode_embedded_webp(raw) if webp else cv.imdecode(np.frombuffer(raw,np.uint8),cv.IMREAD_UNCHANGED)
    if decoded is None or decoded.dtype!=np.uint8 or decoded.ndim!=3 or decoded.shape[2] not in (3,4) or decoded.shape[:2]!=(h,w):
        raise ValueError('invalid embedded RGB image')
    # One float32 RGBA destination, rather than a stack of full-size intermediates.
    result = np.empty((h,w,4),np.float32)
    np.multiply(decoded[:,:,:3][:,:,::-1],np.float32(1/255),out=result[:,:,:3],casting='unsafe')
    if decoded.shape[2]==4:
        np.multiply(decoded[:,:,3],np.float32(1/255),out=result[:,:,3],casting='unsafe')
    else:
        result[:,:,3]=1
    return result
