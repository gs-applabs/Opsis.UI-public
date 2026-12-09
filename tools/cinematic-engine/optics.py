"""Camera rays through a parallel dielectric slab, intersecting actual planes.
Background is a planar photographic plate, not arbitrary 3D geometry."""
import numpy as np
import cv2 as cv

def normalize(x):
    x=np.asarray(x,float);n=np.linalg.norm(x,axis=-1,keepdims=True)
    if not np.isfinite(x).all() or np.any(n<1e-12):raise ValueError('invalid ray/normal')
    return x/n

def snell(ray,normal,n1,n2):
    if not np.isfinite([n1,n2]).all() or min(n1,n2)<=0:raise ValueError('invalid IOR')
    r=normalize(ray);n=normalize(normal);c=-np.sum(r*n,axis=-1,keepdims=True)
    if np.any(c<-1e-9):raise ValueError('normal must oppose ray')
    eta=n1/n2;k=1-eta*eta*(1-np.clip(c,0,1)**2)
    tir=k[...,0]<0
    transmitted=eta*r+(eta*c-np.sqrt(np.maximum(k,0)))*n
    reflected=r+2*c*n
    return normalize(np.where(tir[...,None],reflected,transmitted)),tir

def plane_hit(origin,ray,point,normal):
    den=np.sum(ray*normal,axis=-1)
    numer=np.sum((point-origin)*normal,axis=-1)
    t=np.divide(numer,den,out=np.zeros_like(den),where=np.abs(den)>1e-10)
    valid=(np.abs(den)>1e-10)&(t>0)
    return origin+t[...,None]*ray,valid

def slab_mapping(w,h,focal,depth,thickness,background_depth,ior,normal,row_start=0,row_end=None):
    if not np.isfinite([focal,depth,thickness,background_depth,ior]).all() or min(focal,depth,thickness)<=0 or background_depth<=depth+thickness or not 1<=ior<=2.5:raise ValueError('invalid slab geometry')
    n=normalize(normal)
    if n.shape!=(3,) or n[2]<.85:raise ValueError('slab must face camera')
    row_end=h if row_end is None else row_end
    if not 0<=row_start<row_end<=h:raise ValueError('invalid slab row bounds')
    yy,xx=np.mgrid[row_start:row_end,:w].astype(float)
    rays=normalize(np.stack([(xx+.5-w/2)/focal,(yy+.5-h/2)/focal,np.ones_like(xx)],-1))
    first,ok1=plane_hit(np.zeros(3),rays,np.array([0,0,depth]),n)
    # The normal opposing incoming rays is -n at both forward transmission interfaces.
    inside,tir1=snell(rays,-n,1.,ior)
    second,ok2=plane_hit(first,inside,np.array([0,0,depth])+thickness*n,n)
    outside,tir2=snell(inside,-n,ior,1.)
    hit,ok3=plane_hit(second,outside,np.array([0,0,background_depth]),np.array([0,0,1.]))
    valid=ok1&ok2&ok3&~tir1&~tir2
    mx=hit[...,0]/background_depth*focal+w/2-.5
    my=hit[...,1]/background_depth*focal+h/2-.5
    valid&=(mx>=0)&(mx<=w-1)&(my>=0)&(my<=h-1)
    return np.where(valid,mx,xx).astype(np.float32),np.where(valid,my,yy).astype(np.float32),valid

def refract_slab(roi,mask,t,duration,ior=1.5,depth=2.,thickness=.45,background_depth=5.,tilt=.12,focal=None):
    if roi.ndim!=3 or roi.shape[2]!=3 or roi.dtype!=np.uint8 or mask.shape!=roi.shape[:2] or not np.isfinite(mask).all() or not np.isfinite([t,duration,tilt]).all() or duration<=0 or not 0<=tilt<=.3:raise ValueError('invalid slab layer')
    h,w=roi.shape[:2];focal=max(w,h)*1.5 if focal is None else focal
    a=2*np.pi*(t/duration%1);n=[tilt*np.sin(a),tilt*np.cos(a),1.]
    out=roi.copy()
    for y in range(0,h,64):
        end=min(y+64,h)
        mx,my,valid=slab_mapping(w,h,focal,depth,thickness,background_depth,ior,n,y,end)
        warped=cv.remap(roi,mx,my,cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE)
        alpha=(np.clip(mask[y:end],0,1)*valid)[...,None]
        out[y:end]=np.uint8(np.clip(roi[y:end]*(1-alpha)+warped*alpha+.5,0,255))
    return out
