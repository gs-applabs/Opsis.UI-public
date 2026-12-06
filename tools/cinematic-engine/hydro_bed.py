"""Hydrostatic reconstruction for fully wet periodic shallow water."""
import numpy as np
from bore2d import flux, speeds


def advance_bed(q, bed, dx, dz, dt, g=9.81):
    q, bed = np.asarray(q,float), np.asarray(bed,float)
    if (q.ndim != 3 or q.shape[-1] != 3 or not 8 <= min(q.shape[:2]) <= max(q.shape[:2]) <= 256
        or bed.shape != q.shape[:2] or not np.isfinite(q).all() or not np.isfinite(bed).all()
        or np.any(q[...,0] <= 0) or not np.isfinite([dx,dz,dt,g]).all() or min(dx,dz,dt,g)<=0):
        raise ValueError('invalid bathymetry state')
    sx,sz=speeds(q,g)
    if dt*(sx.max()/dx+sz.max()/dz)>.4+1e-12:raise ValueError('bathymetry CFL exceeded')
    h=q[...,0];out=q.copy()
    for axis,spacing in ((1,dx),(0,dz)):
        right=np.roll(q,-1,axis=axis);rb=np.roll(bed,-1,axis=axis);top=np.maximum(bed,rb)
        hl=h+bed-top;hr=right[...,0]+rb-top
        if min(hl.min(),hr.min())<=1e-8:raise ValueError('wet/dry reconstruction unsupported')
        left_star=q*(hl/h)[...,None];right_star=right*(hr/right[...,0])[...,None]
        speed=np.maximum(speeds(left_star,g)[0 if axis==1 else 1],speeds(right_star,g)[0 if axis==1 else 1])
        f=.5*(flux(left_star,axis,g)+flux(right_star,axis,g)-speed[...,None]*(right_star-left_star))
        fl=f.copy();fr=f.copy();component=1 if axis==1 else 2
        fl[...,component]+=.5*g*(h*h-hl*hl)
        fr[...,component]+=.5*g*(right[...,0]**2-hr*hr)
        out-=dt/spacing*(fl-np.roll(fr,1,axis=axis))
    if not np.isfinite(out).all() or out[...,0].min()<=1e-8:raise RuntimeError('invalid bathymetry update')
    return out


def bed_energy(q,bed,dx,dz,g):
    h=q[...,0]
    return float(np.sum(.5*np.sum(q[...,1:]**2,axis=-1)/h+.5*g*h*h+g*h*bed)*dx*dz)
