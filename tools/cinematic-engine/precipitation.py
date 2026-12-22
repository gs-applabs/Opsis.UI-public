"""Sparse precipitation compositing; identical transfer and rounding to the dense path."""
import cv2 as cv
import numpy as np
from pbr_scene import srgb_to_linear,linear_to_srgb


def composite(bgr,mask,particles,opacity,kind):
    if kind not in ('rain','snow'):
        raise ValueError('precipitation kind required')
    h,w=mask.shape
    # Keep the original operation order and float32 density semantics.
    rho=cv.resize(particles*(.28 if kind=='rain' else .85),(w,h))*mask*opacity
    active=rho>0
    result=bgr.copy()
    if not active.any():return result
    trans=np.exp(-2*rho[active])[:,None]
    rgb=srgb_to_linear(bgr[active,::-1].astype(np.float32)/255)
    smoke=np.asarray((.65,.73,.80) if kind=='rain' else (.92,.95,1.))
    out=rgb*trans+smoke*(1-trans)
    result[active]=np.rint(np.clip(linear_to_srgb(out),0,1)*255).astype(np.uint8)[:,::-1]
    return result
