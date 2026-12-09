"""Deterministic relief materials: moving UVs, stationary environment lighting.
BGR display-space approximation, not a path tracer or physical BRDF certification.
"""
import numpy as np
import cv2 as cv

def smooth(x):
    x=np.clip(x,0,1);return x*x*(3-2*x)

def relief(mask,bevel=3,thickness=3):
    d=cv.distanceTransform(np.uint8(mask>.5),cv.DIST_L2,5)
    return (smooth(d/max(bevel,.01))*thickness).astype(np.float32)

def normal_map(height):
    dx=cv.Sobel(height,cv.CV_32F,1,0,ksize=3)/8
    dy=cv.Sobel(height,cv.CV_32F,0,1,ksize=3)/8
    nz=1/np.sqrt(1+dx*dx+dy*dy)
    return np.dstack([-dx*nz,-dy*nz,nz]).astype(np.float32)

def shade(norm,albedo,roughness=.28,metal=.9):
    # Broad photographic softboxes, darker environment reflected between them.
    x,y,z=np.moveaxis(norm,-1,0)
    def light(v):
        n=np.array(v,np.float32);n/=np.linalg.norm(n);return np.clip(x*n[0]+y*n[1]+z*n[2],0,1)
    diffuse=.13+.33*light((-.45,-.55,.72))+.15*light((.75,.3,.58))
    # Orthographic viewer: reflection R = 2*N*Nz - V.
    rx,ry,rz=2*x*z,2*y*z,2*z*z-1
    width=.06+.35*roughness
    soft=np.exp(-((rx+.39)/(.23+width))**2-((ry+.31)/(.75+width))**2)*np.clip(rz+.25,0,1)
    rim=np.exp(-((rx-.66)/(.19+width))**2-((ry-.12)/(.62+width))**2)
    env=.09+.29*soft+.55*rim+.17*np.clip(ry+.3,0,1)
    return np.clip(albedo*(diffuse[...,None]*(1-.55*metal)+env[...,None]*(.4+.9*metal))+soft[...,None]*np.array([44,51,60],np.float32)+rim[...,None]*np.array([31,28,21],np.float32),0,255).astype(np.uint8)

class ReliefSprite:
    def __init__(self,mask,height,albedo,roughness=.28,metal=.9):
        self.mask=mask.astype(np.float32); self.norm=normal_map(height.astype(np.float32)); self.albedo=albedo.astype(np.float32);self.roughness=roughness;self.metal=metal
        self.h,self.w=mask.shape
        # Prepack premultiplied attributes to avoid dark rim contamination.
        self.attr=np.dstack([self.albedo*self.mask[...,None],self.norm*self.mask[...,None],self.mask]).astype(np.float32)
    def draw(self,dst,center,angle=0):
        h,w=self.h,self.w;cx,cy=center;x=max(0,int(cx-w/2));y=max(0,int(cy-h/2));x1=min(dst.shape[1],int(cx+w/2)+1);y1=min(dst.shape[0],int(cy+h/2)+1)
        if x1<=x or y1<=y:return
        M=cv.getRotationMatrix2D(((w-1)/2,(h-1)/2),-np.degrees(angle),1);M[:,2]+=[cx-(w-1)/2-x,cy-(h-1)/2-y]
        # OpenCV limits channel count of some image operations; two passes.
        q1=cv.warpAffine(self.attr[:,:,:4],M,(x1-x,y1-y),flags=cv.INTER_LINEAR)
        q2=cv.warpAffine(self.attr[:,:,4:],M,(x1-x,y1-y),flags=cv.INTER_LINEAR)
        a=q2[:,:,2];den=np.maximum(a,.001);alb=q1[:,:,:3]/den[...,None];nx=q1[:,:,3]/den;ny=q2[:,:,0]/den;nz=q2[:,:,1]/den
        c,s=np.cos(angle),np.sin(angle);norm=np.dstack([c*nx-s*ny,s*nx+c*ny,nz]);norm/=np.maximum(np.linalg.norm(norm,axis=2,keepdims=True),.001)
        rgb=shade(norm,alb,self.roughness,self.metal);roi=dst[y:y1,x:x1];roi[:]=np.uint8(roi*(1-a[...,None])+rgb*a[...,None])
