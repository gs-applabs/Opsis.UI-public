"""Reduce constant linear clearcoat factor/roughness maps without resampling.
No approximation, GPU bindings, or spatial/normal-map support.
"""
import numpy as np


def constant_channel(texture, channel):
    if texture is None:
        return 1.0
    q = np.asarray(texture)
    if (q.ndim != 3 or q.shape[2] != 3 or min(q.shape[:2]) < 1
            or max(q.shape[:2]) > 4096 or q.dtype.kind not in 'fiu'
            or not np.isfinite(q).all() or np.any((q < 0) | (q > 1))):
        raise ValueError('invalid clearcoat texture')
    plane = q[..., channel]
    value = plane[0, 0]
    if not np.all(plane == value):
        raise ValueError('spatial clearcoat textures require CPU renderer')
    return float(value)


def coat_factors(material, enabled):
    if type(enabled) is not bool:
        raise ValueError('explicit clearcoat opt-in required')
    factor, roughness = material.clearcoat_factor, material.clearcoat_roughness
    from clearcoat import validate
    validate(factor, roughness)
    maps = (material.clearcoat_texture, material.clearcoat_roughness_texture,
            material.clearcoat_normal_texture)
    if not enabled:
        if any(t is not None for t in maps):
            raise ValueError('clearcoat textures require CPU renderer or explicit scalar candidate')
        if factor:
            raise ValueError('clearcoat requires CPU renderer or extended scalar payload')
        return factor, roughness
    if maps[2] is not None:
        raise ValueError('clearcoat normal textures require CPU renderer')
    # glTF uses R for strength and G for roughness; unused channels need
    # not be constant. Linear filtering/mipmaps preserve constant channels.
    return factor * constant_channel(maps[0], 0), roughness * constant_channel(maps[1], 1)
