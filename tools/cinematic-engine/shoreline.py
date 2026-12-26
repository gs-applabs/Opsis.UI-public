"""Positivity-preserving hydrostatic reconstruction for wet/dry shallow water.
Finite-volume periodic hydraulic run-up, not overturning 3-D fluid simulation.
"""
import numpy as np

DRY = 1e-10


def velocities(q):
    return np.divide(q[..., 1:], q[..., :1], out=np.zeros_like(q[..., 1:]),
                     where=q[..., :1] > DRY)


def wet_speeds(q, g):
    v = velocities(q)
    c = np.sqrt(np.maximum(q[..., 0], 0) * g)
    return np.abs(v[..., 0]) + c, np.abs(v[..., 1]) + c


def wet_energy(q, bed, dx, dz, g):
    h = q[..., 0]
    v = velocities(q)
    return float(np.sum(.5*h*np.sum(v*v, axis=-1) + .5*g*h*h + g*h*bed)*dx*dz)


def advance_shoreline(q, bed, dx, dz, dt, g=9.81, *, flux_scheme="rusanov"):
    if flux_scheme not in ("rusanov","hll"):raise ValueError("unsupported shoreline flux")
    q, bed = np.asarray(q, float), np.asarray(bed, float)
    if (q.ndim != 3 or q.shape[-1] != 3 or not 8 <= min(q.shape[:2]) <= max(q.shape[:2]) <= 256
        or bed.shape != q.shape[:2] or not np.isfinite(q).all() or not np.isfinite(bed).all()
        or np.any(q[..., 0] < 0) or not np.isfinite([dx,dz,dt,g]).all() or min(dx,dz,dt,g) <= 0):
        raise ValueError('invalid shoreline state')
    if np.any(np.abs(q[..., 1:][q[..., 0] <= DRY]) > DRY):
        raise ValueError('nonzero dry-cell momentum')
    sx, sz = wet_speeds(q, g)
    if dt*(sx.max()/dx + sz.max()/dz) > (.2 if flux_scheme=="hll" else .4) + 1e-12:
        raise ValueError('shoreline CFL exceeded')
    h = q[..., 0]
    v = velocities(q)
    out = q.copy()
    for axis, spacing, component in ((1, dx, 1), (0, dz, 2)):
        rh, rb, rv = np.roll(h, -1, axis), np.roll(bed, -1, axis), np.roll(v, -1, axis)
        top = np.maximum(bed, rb)
        hl, hr = np.maximum(h+bed-top, 0), np.maximum(rh+rb-top, 0)
        left = np.concatenate((hl[..., None], hl[..., None]*v), axis=-1)
        right = np.concatenate((hr[..., None], hr[..., None]*rv), axis=-1)
        lv, rvel = v[..., component-1], rv[..., component-1]
        fl, fr = left*lv[..., None], right*rvel[..., None]
        fl[..., component] += .5*g*hl*hl
        fr[..., component] += .5*g*hr*hr
        speed = np.maximum(np.abs(lv)+np.sqrt(g*hl), np.abs(rvel)+np.sqrt(g*hr))
        if flux_scheme=="hll":
            from shoreline_hll import flux
            f=flux(left,right,fl,fr,lv,rvel,g,DRY)
        else:f = .5*(fl+fr-speed[..., None]*(right-left))
        lc, rc = f.copy(), f.copy()
        lc[..., component] += .5*g*(h*h-hl*hl)
        rc[..., component] += .5*g*(rh*rh-hr*hr)
        out -= dt/spacing*(lc-np.roll(rc, 1, axis))
    if not np.isfinite(out).all() or out[..., 0].min() < -1e-12:
        raise RuntimeError('invalid shoreline update')
    out[..., 0] = np.maximum(out[..., 0], 0)
    out[..., 1:][out[..., 0] <= DRY] = 0
    return out
