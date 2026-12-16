"""Authored water optical plates: Snell/Fresnel, absorption and bounded caustic proxy.
Screen-space approximation, not arbitrary 3-D ray tracing or measured caustics.
"""
import math
import cv2 as cv
import numpy as np


def dielectric(cosine, ior=1.333):
    """Unpolarized Fresnel reflectance and transmitted cosine, air to water."""
    c=np.asarray(cosine,dtype=np.float32)
    if not math.isfinite(ior) or not 1<=ior<=2 or not np.isfinite(c).all() or np.any((c<0)|(c>1)):
        raise ValueError('invalid dielectric incidence')
    ct=np.sqrt(np.maximum(0,1-(1-c*c)/(ior*ior)))
    if ior==1:return np.zeros_like(c),ct
    rs=(c-ior*ct)/(c+ior*ct)
    rp=(ior*c-ct)/(ior*c+ct)
    return .5*(rs*rs+rp*rp),ct


def linear(rgb):
    x=np.asarray(rgb,np.float32)/255
    return np.where(x<=.04045,x/12.92,((x+.055)/1.055)**2.4)


def display(x):
    x=np.clip(x,0,1)
    return np.where(x<=.0031308,12.92*x,1.055*x**(1/2.4)-.055)*255


def focusing(dx,dy):
    """Inverse area Jacobian of the local transmitted-ray mapping, capped at folds."""
    ax=np.gradient(dx,axis=1);ay=np.gradient(dx,axis=0)
    bx=np.gradient(dy,axis=1);by=np.gradient(dy,axis=0)
    det=(1+ax)*(1+by)-ay*bx
    return np.clip(1/np.maximum(np.abs(det),.4),.6,2.5)


class WaterOptics:
    def __init__(self,drive,mask,bottom,reflection,*,ior=1.333,depth=.35,
                 absorption=(.12,.22,.45),distortion=12.,caustics=.35,opacity=.9,view_tilt=.35):
        mask=np.asarray(mask,np.float32)
        if mask.ndim!=2 or min(mask.shape)<2 or mask.shape!=drive.mask.shape or not np.isfinite(mask).all() or np.any((mask<0)|(mask>drive.mask+1e-6)) or not np.any(mask>0):
            raise ValueError('optical mask must lie within visible named water')
        for image in (bottom,reflection):
            if image.dtype!=np.uint8 or image.shape!=(*mask.shape,3):raise ValueError('authored BGR8 optical plates required')
        values=(ior,depth,distortion,caustics,opacity,view_tilt)
        if any(type(x) not in (int,float) or not math.isfinite(x) for x in values) or not (1<=ior<=2 and 0<=depth<=20 and 0<=distortion<=32 and 0<=caustics<=1 and 0<=opacity<=1 and 0<=view_tilt<=.85):
            raise ValueError('invalid water optical parameters')
        absorption=np.asarray(absorption,np.float32)
        if absorption.shape!=(3,) or not np.isfinite(absorption).all() or np.any((absorption<0)|(absorption>10)):
            raise ValueError('invalid BGR absorption coefficients')
        self.drive=drive;self.mask=mask.copy();self.bottom=bottom.copy();self.reflection=reflection.copy()
        self.ior=ior;self.depth=depth;self.absorption=absorption;self.distortion=distortion
        self.caustics=caustics;self.opacity=opacity;self.view_tilt=view_tilt
        self.y,self.x=np.mgrid[:mask.shape[0],:mask.shape[1]].astype(np.float32)

    def fields(self,t,duration):
        detail,_=self.drive.fields(t,duration)
        # Smooth the authored field to avoid discontinuities at polyline corners.
        height=cv.GaussianBlur(detail.astype(np.float32),(0,0),1.2)
        nx=-np.gradient(height,axis=1)*2;ny=-np.gradient(height,axis=0)*2
        inv=1/np.sqrt(1+nx*nx+ny*ny);nx*=inv;ny*=inv;nz=inv
        iy=self.view_tilt;iz=-math.sqrt(1-iy*iy)
        c=np.clip(-iy*ny-iz*nz,0,1)
        f,ct=dielectric(c,self.ior);eta=1/self.ior;k=eta*c-ct
        # Register a flat surface to the authored plates; only dynamic deviations shift it.
        dx=k*nx*self.distortion;dy=k*ny*self.distortion
        rx=2*c*nx*self.distortion;ry=2*c*ny*self.distortion
        light=1+self.caustics*(focusing(dx,dy)-1)
        trans=np.exp(-self.absorption[None,None,:]*(self.depth/np.maximum(ct,.1))[...,None])
        return dx,dy,rx,ry,f,light,trans

    def apply(self,bgr,t,duration):
        if bgr.dtype!=np.uint8 or bgr.shape!=(*self.mask.shape,3):raise ValueError('invalid water optical target')
        dx,dy,rx,ry,f,light,trans=self.fields(t,duration)
        def sample(plate,ox,oy):
            return linear(cv.remap(plate,self.x+ox,self.y+oy,cv.INTER_LINEAR,borderMode=cv.BORDER_REFLECT_101))
        bottom=sample(self.bottom,dx,dy)*trans*light[...,None]
        reflected=sample(self.reflection,rx,ry)
        # Blend in linear light and preserve every zero-mask pixel exactly.
        target=bottom*(1-f[...,None])+reflected*f[...,None]
        gain=self.mask[...,None]*self.opacity
        result=display(linear(bgr)*(1-gain)+target*gain)
        return np.where(gain>0,np.rint(result).clip(0,255).astype(np.uint8),bgr)
