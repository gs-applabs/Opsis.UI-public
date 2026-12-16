"""Bounded NCNN sequence profiles and exact manifest pins."""
import hashlib
import re
from pathlib import Path

MAX_MEDIA_BYTES = 512 * 1024**2


def verify_manifest_pin(path, expected=None, required=False):
    p = Path(path)
    if p.is_symlink() or not p.is_file() or not 0 < p.stat().st_size <= 2 * 1024**2:
        raise ValueError('invalid model manifest')
    actual = hashlib.sha256(p.read_bytes()).hexdigest()
    if expected is None:
        if required:
            raise ValueError('explicit model manifest SHA256 required')
    elif not isinstance(expected, str) or not re.fullmatch(r'[a-f0-9]{64}', expected) or actual != expected:
        raise ValueError('model manifest pin mismatch')
    return actual


def sequence_profile(kind, width, height, count, fps, scale=2, chain=False, end='hold', full=False):
    if kind not in ('rife', 'realesrgan') or type(chain) is not bool or type(full) is not bool or (chain and kind != 'rife'):
        raise ValueError('invalid NCNN pipeline')
    if any(type(x) is not int for x in (width, height, count, fps, scale)) or not 2 <= count <= 3600 or not 1 <= fps <= (30 if kind == 'rife' else 60) or not 1 <= width <= 3840 or not 1 <= height <= 2160:
        raise ValueError('invalid source profile')
    if count > fps * 60 or end not in ('hold', 'loop') or (kind != 'rife' and end != 'hold'):
        raise ValueError('invalid duration or endpoint mode')
    sr = kind == 'realesrgan' or chain
    if sr and scale not in (2, 3, 4):
        raise ValueError('invalid upscale factor')
    out_w, out_h = (width * scale, height * scale) if sr else (width, height)
    multiplier = 2 if kind == 'rife' else 1
    frames, out_fps = count * multiplier, fps * multiplier
    if out_w > 3840 or out_h > 2160 or out_w % 2 or out_h % 2:
        raise ValueError('invalid output dimensions')
    if full and ((out_w, out_h) not in ((1920, 1080), (3840, 2160)) or out_fps != 60 or not 30 * fps <= count <= 60 * fps or count % fps or (kind == 'rife' and end != 'loop')):
        raise ValueError('full wallpaper profile requires FHD/UHD 60fps, 30..60 whole seconds and loop interpolation')
    return out_w, out_h, frames, out_fps
