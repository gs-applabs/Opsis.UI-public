"""Deterministic CPU image-based light: low-order SH diffuse irradiance and
roughness-dependent latlong reflection mip approximation, not path tracing.
Coordinates match camera-space XYZ; +Y is the north pole of the HDR map.
"""
import numpy as np
import cv2 as cv
from pbr_scene import unit
from specular_factors import payload,mixed_endpoints,custom

def basis(d):
    x,y,z=np.moveaxis(d,-1,0)
    return np.stack([np.full_like(x,.2820947918),.4886025119*x,.4886025119*y,.4886025119*z,1.0925484306*x*y,1.0925484306*y*z,.3153915653*(3*z*z-1),1.0925484306*x*z,.5462742153*(x*x-y*y)],-1)

class Environment:
    def __init__(self,rgb,strength=1.,yaw=0.):
        rgb=np.asarray(rgb,np.float32)
        if rgb.ndim!=3 or rgb.shape[2]!=3 or min(rgb.shape[:2])<2 or not np.isfinite(rgb).all() or np.any(rgb<0) or not np.isfinite(strength) or strength<0 or not np.isfinite(yaw):raise ValueError('invalid HDR environment')
        self.strength=float(strength);self.yaw=float(yaw)
        w=min(256,rgb.shape[1]);h=min(128,rgb.shape[0]);a=cv.resize(rgb,(w,h),interpolation=cv.INTER_AREA)
        theta=(np.arange(h)+.5)*np.pi/h;phi=(np.arange(w)+.5)*2*np.pi/w-np.pi
        t,p=np.meshgrid(theta,phi,indexing='ij');d=np.stack([np.sin(t)*np.cos(p),np.cos(t),np.sin(t)*np.sin(p)],-1)
        weights=np.sin(t);weights*=4*np.pi/weights.sum();self.sh=np.einsum('hwk,hwc,hw->kc',basis(d),a,weights)*np.array([np.pi]+[2*np.pi/3]*3+[np.pi/4]*5)[:,None]
        # Prefiltered reflections, latitude/longitude box mips; approximate roughness.
        self.mips=[a]
        while min(a.shape[:2])>2:
            # Native texture mips halve each dimension with floor rounding.
            # An odd 3-pixel axis must become 1, not a nonstandard 2.
            a=cv.resize(a,(max(1,a.shape[1]//2),max(1,a.shape[0]//2)),interpolation=cv.INTER_AREA);self.mips.append(a)
        self.average=np.einsum('hwc,hw->c',self.mips[0],weights)/(4*np.pi)
    @classmethod
    def load(cls,path,**kwargs):
        a=cv.imread(str(path),cv.IMREAD_UNCHANGED)
        if a is None or a.dtype.kind!='f' or a.ndim!=3 or a.shape[2]!=3:raise ValueError('expected linear RGB HDR/EXR image')
        return cls(a[:,:,::-1],**kwargs)
    def rotate(self,d):
        x,y,z=np.moveaxis(unit(d),-1,0);c=np.cos(self.yaw);s=np.sin(self.yaw);return np.stack([c*x+s*z,y,-s*x+c*z],-1)
    def diffuse(self,n):return np.maximum(basis(self.rotate(n))@self.sh,0)*self.strength/np.pi
    def reflection(self,r,rough):
        r=self.rotate(r);u=np.arctan2(r[:,2],r[:,0])/(2*np.pi)+.5;v=np.arccos(np.clip(r[:,1],-1,1))/np.pi
        levels=np.clip(np.asarray(rough,float),0,1)*(len(self.mips)-1);lo=np.floor(levels).astype(int);mix=levels-lo;out=np.zeros((len(r),3))
        def lookup(tex,idx):
            h,w=tex.shape[:2];x=u[idx]*w-.5;y=np.clip(v[idx]*h-.5,0,h-1);i=np.floor(x).astype(int);j=np.floor(y).astype(int);a=(x-i)[:,None];b=(y-j)[:,None]
            return (tex[j,i%w]*(1-a)+tex[j,(i+1)%w]*a)*(1-b)+(tex[np.minimum(j+1,h-1),i%w]*(1-a)+tex[np.minimum(j+1,h-1),(i+1)%w]*a)*b
        for k,tex in enumerate(self.mips):
            idx=lo==k
            if np.any(idx):out[idx]+=lookup(tex,idx)*(1-mix[idx,None])
            idx=lo+1==k
            if np.any(idx):out[idx]+=lookup(tex,idx)*mix[idx,None]
        return out*self.strength
    def shade(self,base,metal,rough,n,v,ior=1.5,specular_factor=1.,specular_color=(1.,1.,1.),sampled_specular=None):
        nv=np.clip(np.sum(n*v,axis=1),0,1)[:,None];f0,f90=mixed_endpoints(base,metal,ior,specular_factor,specular_color,sampled_specular);f=f0+(np.maximum(f90*(1-rough[:,None]),f0)-f0)*(1-nv)**5
        diffuse_weight=1-f
        if sampled_specular is not None or custom(specular_factor,specular_color):
            q=payload(ior,specular_factor,specular_color) if sampled_specular is None else sampled_specular;fd=q[...,:3]+(np.maximum(q[...,3:4]*(1-rough[:,None]),q[...,:3])-q[...,:3])*(1-nv)**5
            diffuse_weight=1-np.max(fd,axis=1,keepdims=True)
        return self.diffuse(n)*base*(1-metal[:,None])*diffuse_weight+self.reflection(2*nv*n-v,rough)*f
