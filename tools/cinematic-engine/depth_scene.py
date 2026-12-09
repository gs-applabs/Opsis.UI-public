"""CPU opaque triangle renderer with a shared camera and near-plane clipping.
Camera convention: +Z forward, +Y down. Flat diffuse materials, not full PBR.
"""
import numpy as np


def clip_near(vertices, near):
    """Clip a convex polygon in camera space against z >= near."""
    out=[]
    for a,b in zip(vertices,np.roll(vertices,-1,axis=0)):
        inside=a[2]>=near; nxt=b[2]>=near
        if inside: out.append(a.copy())
        if inside!=nxt:
            q=a+(b-a)*((near-a[2])/(b[2]-a[2]));q[2]=near;out.append(q)
    return np.asarray(out,dtype=float).reshape(-1,3)


class DepthScene:
    def __init__(self,w,h,focal,near=.05,center=None):
        if min(w,h,focal,near)<=0:raise ValueError('invalid camera')
        self.w,self.h,self.focal,self.near=int(w),int(h),float(focal),float(near)
        self.center=np.asarray(center if center is not None else (w/2,h/2),float)
        self.depth=np.full((h,w),np.inf,np.float32);self.rgba=np.zeros((h,w,4),np.uint8)
    def add(self,vertices,faces,color=(115,160,200),occlusion=None):
        v=np.asarray(vertices,float);faces=np.asarray(faces,int)
        if v.ndim!=2 or v.shape[1]!=3 or not np.isfinite(v).all():raise ValueError('invalid vertices')
        if faces.ndim!=2 or faces.shape[1]!=3 or np.any(faces<0) or np.any(faces>=len(v)):raise ValueError('invalid triangle indices')
        if occlusion is not None and (occlusion.shape!=(self.h,self.w) or not np.isfinite(occlusion).all() or np.any((occlusion<0)|(occlusion>1))):raise ValueError('invalid occlusion mask')
        for ids in faces:
            p=v[ids];normal=np.cross(p[1]-p[0],p[2]-p[0]);norm=np.linalg.norm(normal)
            if norm<1e-10:continue
            normal/=norm;light=.28+.72*abs(normal@np.array([-.35,-.65,-.674]));rgb=np.uint8(np.clip(np.array(color)*light,0,255))
            poly=clip_near(p,self.near)
            for i in range(1,len(poly)-1):self.triangle(poly[[0,i,i+1]],rgb,occlusion)
    def triangle(self,p,rgb,occlusion):
        z=p[:,2];xy=p[:,:2]/z[:,None]*self.focal+self.center
        a,b,c=xy;x0=max(0,int(np.floor(xy[:,0].min())));x1=min(self.w,int(np.ceil(xy[:,0].max()))+1);y0=max(0,int(np.floor(xy[:,1].min())));y1=min(self.h,int(np.ceil(xy[:,1].max()))+1)
        if x1<=x0 or y1<=y0:return
        yy,xx=np.mgrid[y0:y1,x0:x1];den=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
        if abs(den)<1e-10:return
        l=((b[1]-c[1])*(xx-c[0])+(c[0]-b[0])*(yy-c[1]))/den;m=((c[1]-a[1])*(xx-c[0])+(a[0]-c[0])*(yy-c[1]))/den;n=1-l-m
        d=1/np.maximum(l/z[0]+m/z[1]+n/z[2],1e-10);dr=self.depth[y0:y1,x0:x1];mask=(l>=-1e-9)&(m>=-1e-9)&(n>=-1e-9)&(d<dr)
        # Shared-depth mode supports opaque meshes and binary holdout. Feathered
        # mattes belong at group-composite time, not in an opaque z-buffer.
        if occlusion is not None:mask&=occlusion[y0:y1,x0:x1]<.5
        roi=self.rgba[y0:y1,x0:x1];roi[mask,:3]=rgb;roi[mask,3]=255;dr[mask]=d[mask]
    def composite(self,background):
        if background.shape!=(self.h,self.w,3):raise ValueError('invalid background')
        return np.where(self.rgba[:,:,3:4]>0,self.rgba[:,:,:3],background)
