"""Pack the extra specular uniform and independent UVs for the Vulkan shader.
Keep raw colored F0 before the sampled-color clamp; no early saturation.
"""
import numpy as np
from specular_factors import dielectric_f0,payload,custom

def material_uniform(ior,factor,color,mapped):
    payload(ior,factor,color)
    raw=np.asarray(color,float)*dielectric_f0(ior)
    if np.any(raw>np.finfo(np.float32).max):raise ValueError("specular color exceeds Vulkan float32 range")
    return np.array([*raw,factor,float(mapped or custom(factor,color)),0,0,0],np.float32)

def pack_uv(strength_uv,color_uv):
    a=np.asarray(strength_uv,float);b=np.asarray(color_uv,float)
    if a.ndim!=2 or a.shape[1]!=2 or b.shape!=a.shape or not np.isfinite(a).all() or not np.isfinite(b).all():raise ValueError("invalid specular UV data")
    q=np.ascontiguousarray(np.column_stack([a,b]),np.float32)
    if not np.isfinite(q).all():raise ValueError("specular UV exceeds float32 range")
    return q
