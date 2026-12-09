"""Exact piecewise-constant emission/absorption integration, linear RGB."""
import numpy as np


def integrate(density, emission, extinction=4.):
    rho=np.asarray(density,float);j=np.asarray(emission,float)
    if (rho.ndim!=3 or not 1<=rho.size<=65536 or j.shape!=(*rho.shape,3)
        or not np.isfinite(rho).all() or not np.isfinite(j).all() or np.any(rho<0) or np.any(rho>100)
        or np.any(j<0) or np.any(j>100) or not np.isfinite(extinction) or not 0<=extinction<=100):
        raise ValueError('invalid radiative transport state')
    dz=1/rho.shape[0];tau=extinction*rho*dz
    attenuation=np.exp(-tau)
    prefix=np.concatenate([np.ones_like(tau[:1]),np.cumprod(attenuation[:-1],axis=0)],axis=0)
    weight=np.divide(-np.expm1(-tau),tau,out=np.ones_like(tau),where=tau>0)
    return -np.expm1(-tau.sum(axis=0)),np.sum(prefix[...,None]*weight[...,None]*j*dz,axis=0)


def project_fire_exact(state,extinction=4.):
    a=np.asarray(state,float)
    if a.ndim!=4 or a.shape[0]!=2 or not np.isfinite(a).all() or np.any(a<0):raise ValueError('invalid fire state')
    rho,heat=a;hot=np.clip((heat-.25)/2,0,1)
    # Artistic heat palette, not calibrated blackbody radiance.
    j=3*np.stack([hot,hot**1.7*.65,hot**3*.25],axis=-1)
    return integrate(rho,j,extinction)
