"""Bounded GPU fragment readback resolver; exact ordering for distinct camera depths.
Opaque background is existing 8-bit sRGB target; fragment colors are linear.
No silent overflow, coincident surfaces, or unbounded host/GPU memory.
"""
import numpy as np
from pbr_scene import srgb_to_linear,linear_to_srgb

def buffer_budget(w,h,capacity):
    if any(type(x) is not int for x in (w,h,capacity)) or min(w,h)<1 or not 1<=capacity<=16:raise ValueError("invalid fragment capacity")
    n=w*h*(4+32*capacity)
    if n>128*1024**2:raise ValueError("fragment buffer exceeds 128 MiB budget")
    return n

def resolve_fragments(background,opaque_depth,counts,records):
    h,w=background.shape[:2];k=records.shape[2]
    buffer_budget(w,h,k)
    if background.dtype!=np.uint8 or background.shape!=(h,w,3) or opaque_depth.shape!=(h,w) or counts.shape!=(h,w) or records.shape!=(h,w,k,8):raise ValueError("invalid fragment inventory")
    if np.any(counts>k):raise RuntimeError("fragment capacity exceeded; no incomplete render returned")
    if np.isnan(opaque_depth).any() or np.any(opaque_depth<=0):raise ValueError("invalid opaque depth")
    result=background.copy()
    # Bounded scanline chunks; only occupied pixels are sorted.
    for y in range(h):
        xs=np.flatnonzero(counts[y])
        if not len(xs):continue
        data=records[y,xs];valid=np.arange(k)[None,:]<counts[y,xs,None]
        color=data[:,:,:4];depth=data[:,:,4]
        if not np.isfinite(data[valid]).all() or np.any(depth[valid]<=0) or np.any((color[valid,3]<0)|(color[valid,3]>1)):raise ValueError("invalid fragment values")
        visible=valid & (depth<opaque_depth[y,xs,None])
        order=np.argsort(np.where(visible,depth,-np.inf),axis=1)[:,::-1]
        sorted_d=np.take_along_axis(depth,order,axis=1)
        sorted_v=np.take_along_axis(visible,order,axis=1)
        if np.any(sorted_v[:,1:] & sorted_v[:,:-1] & (np.abs(sorted_d[:,1:]-sorted_d[:,:-1])<=1e-6)):raise RuntimeError("coincident transparent depths; choose CPU renderer explicitly")
        sorted_c=np.take_along_axis(color,order[:,:,None],axis=1)
        rgb=srgb_to_linear(background[y,xs,::-1].astype(float)/255)
        for i in range(k):
            mask=sorted_v[:,i];a=sorted_c[mask,i,3:4]
            rgb[mask]=np.clip(sorted_c[mask,i,:3],0,1)*a+rgb[mask]*(1-a)
        result[y,xs]=np.uint8(np.clip(linear_to_srgb(rgb[:,::-1])*255+.5,0,255))
    return result

def tile_plan(w,h,capacity,max_rows=None):
    """Horizontal scissor bands. Bound each live GPU fragment allocation to 16 MiB."""
    if any(type(x) is not int for x in (w,h,capacity)) or not 1<=w<=3840 or not 1<=h<=2160 or not 1<=capacity<=16:raise ValueError("invalid tile dimensions or capacity")
    rows=min(h,256,(16*1024**2)//(w*(4+32*capacity)))
    if max_rows is not None:
        if type(max_rows) is not int or max_rows<1:raise ValueError("invalid tile rows")
        rows=min(rows,max_rows)
    if rows<1:raise ValueError("one scanline exceeds tile budget")
    return [(y,min(rows,h-y)) for y in range(0,h,rows)]
