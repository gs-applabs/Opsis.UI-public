"""Deterministic orthographic emission/absorption projection of scalar OpenVDB grids.
Input axes XYZ, view along +Y, image vertical +Z. Artistic, not radiometric CFD.
"""
import numpy as np

def project(density,flame=None):
    d=np.asarray(density,dtype=np.float32)
    f=np.zeros_like(d) if flame is None else np.asarray(flame,dtype=np.float32)
    if d.ndim!=3 or f.shape!=d.shape or min(d.shape)<1 or max(d.shape)>80 or not np.isfinite(d).all() or not np.isfinite(f).all() or min(float(d.min()),float(f.min()))<0:
        raise ValueError("invalid scalar volume")
    # Integrate each ray front-to-back, with attenuation by real smoke density.
    # Emission is driven ONLY by real flame values, never by time/noise.
    ds=4/d.shape[1];tau=np.clip(d*2.5*ds,0,80)
    alpha=-np.expm1(-tau)
    trans=np.exp(-(np.cumsum(tau,axis=1)-tau))
    light=np.exp(-np.flip(np.cumsum(np.flip(d,axis=2),axis=2),axis=2)*ds*.7)
    soot=(trans*alpha*(.22+.78*light)).sum(axis=1)
    # Integrate emission over each cell, including zero-density cells.
    length=np.divide(alpha,tau,out=np.ones_like(tau),where=tau>1e-8)*ds
    fire=(trans*length*np.clip(f,0,10)*3).sum(axis=1)
    remaining=np.exp(-tau.sum(axis=1))
    rgb=soot[...,None]*np.array([.22,.25,.30])+fire[...,None]*np.array([1.,.28,.035])+remaining[...,None]*np.array([.015,.022,.035])
    rgb=1-np.exp(-np.maximum(rgb,0))
    srgb=np.where(rgb<=.0031308,12.92*rgb,1.055*rgb**(1/2.4)-.055)
    return np.uint8(np.clip(srgb.transpose(1,0,2)[::-1],0,1)*255+.5)
