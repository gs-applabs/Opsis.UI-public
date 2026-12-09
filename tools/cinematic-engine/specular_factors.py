"""Scalar/colored dielectric specular factors for the existing GGX approximation.
glTF KHR_materials_specular factors and sampled textures.
"""
import numpy as np

def dielectric_f0(ior):
    if type(ior) not in (int,float) or not np.isfinite(ior) or (ior!=0 and ior<1):raise ValueError("invalid IOR")
    return 1. if ior==0 else .04 if ior==1.5 else (1-2/(ior+1))**2

def payload(ior=1.5,factor=1.,color=(1.,1.,1.)):
    if type(factor) not in (int,float) or not np.isfinite(factor) or not 0<=factor<=1:raise ValueError("invalid specular factor")
    if not isinstance(color,(tuple,list,np.ndarray)) or len(color)!=3 or any(isinstance(v,(bool,np.bool_)) or not isinstance(v,(int,float,np.integer,np.floating)) for v in color):raise ValueError("invalid specular color")
    c=np.asarray(color,float)
    if c.shape!=(3,) or not np.isfinite(c).all() or np.any(c<0):raise ValueError("invalid specular color")
    f0=dielectric_f0(ior)
    return np.r_[np.minimum(c*f0,1)*factor,factor]

def textured_payload(ior,factor,color,strength_samples,color_samples):
    """Samples are already filtered: scalar alpha and linear RGB, respectively."""
    payload(ior,factor,color)
    s=np.asarray(strength_samples,float);c=np.asarray(color_samples,float)
    if s.ndim!=1 or c.shape!=(len(s),3) or not np.isfinite(s).all() or not np.isfinite(c).all() or np.any((s<0)|(s>1)) or np.any((c<0)|(c>1)):raise ValueError("invalid specular texture samples")
    weight=(factor*s)[:,None]
    return np.concatenate([np.minimum(c*np.asarray(color,float)*dielectric_f0(ior),1)*weight,weight],axis=1)

def mixed_endpoints(base,metal,ior=1.5,factor=1.,color=(1.,1.,1.),sampled=None):
    q=payload(ior,factor,color) if sampled is None else np.asarray(sampled,float)
    m=np.asarray(metal)[...,None]
    if q.shape not in ((4,),(*m.shape[:-1],4)) or not np.isfinite(q).all() or np.any((q<0)|(q>1)) or np.any(q[...,:3]>q[...,3:4]):raise ValueError("invalid sampled Fresnel endpoints")
    return q[...,:3]*(1-m)+base*m,q[...,3:4]*(1-m)+m

def schlick(f0,f90,cosine):
    c=np.clip(np.asarray(cosine,float),0,1)[...,None]
    return f0+(f90-f0)*(1-c)**5

def custom(factor,color):
    return factor!=1 or not np.array_equal(color,[1,1,1])
