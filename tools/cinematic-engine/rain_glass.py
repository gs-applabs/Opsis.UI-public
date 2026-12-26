"""Authored curved droplet lenses in the existing masked scene pipeline.

Screen-space optical approximation with Snell refraction and Fresnel rim,
not a Navier-Stokes or physical contact-line solver. Stateless periodic motion.
"""
import math
import cv2 as cv
import numpy as np
from optics import snell


class RainGlass:
    def __init__(self,mask,*,seed=2519,count=36,ior=1.333,strength=3.5):
        mask=np.asarray(mask,np.float32)
        if (mask.ndim!=2 or min(mask.shape)<2 or mask.size>3840*2160 or
                not np.isfinite(mask).all() or np.any((mask<0)|(mask>1))):
            raise ValueError('invalid glass mask')
        if type(seed) is not int or type(count) is not int or not 1<=count<=96 or not np.isfinite([ior,strength]).all() or not 1.05<=ior<=1.6 or not .1<=strength<=6:
            raise ValueError('invalid droplet settings')
        self.mask=mask.copy();self.h,self.w=mask.shape;self.ior=ior;self.strength=strength
        rng=np.random.default_rng(seed)
        self.drops=[]
        for i in range(count):
            # Three distinct speed families, including slow surface beads.
            self.drops.append((float(rng.uniform(.035,.965)),float(rng.random()),
                               float(rng.uniform(.028,.052) if i%3==0 else rng.uniform(.008,.025)),(2,3,5,7)[i%4],
                               float(rng.uniform(-.045,.045)),float(rng.uniform(0,2*np.pi)),i%4==0))

    def positions(self,t,duration):
        if not math.isfinite(t) or not math.isfinite(duration) or duration<=0:raise ValueError('invalid time')
        p=t%duration/duration;result=[]
        for x,b,r,k,drift,phi,bead in self.drops:
            q=(p*k+b)%1
            if bead:
                # Stick-slip: a slow suspended bead grows, stretches, then releases.
                y=-.13+1.26*(q*q*(3-2*q));s=.76+.24*np.sin(np.pi*q)
                aspect=1.05+.6*q*q
            else:
                y=-.13+1.26*q**1.38;s=.85+.15*np.sin(np.pi*q)
                aspect=1.35+.75*q
            xx=x+drift*np.sin(2*np.pi*q+phi)
            result.append((xx*self.w,y*self.h,r*self.h*s,aspect))
        return result

    def apply(self,bgr,t,duration):
        if bgr.dtype!=np.uint8 or bgr.shape!=(*self.mask.shape,3):raise ValueError('invalid glass target')
        result=bgr.copy();h,w=self.h,self.w
        # All droplets sample the same preceding scene; no recursive sampling.
        for cx,cy,r,aspect in self.positions(t,duration):
            rx=max(1.,r);ry=max(1.,r*aspect)
            x0=max(0,int(cx-rx*1.14)-1);x1=min(w,int(cx+rx*1.14)+2)
            y0=max(0,int(cy-ry*1.14)-1);y1=min(h,int(cy+ry*1.14)+2)
            if x0>=x1 or y0>=y1:continue
            mask=self.mask[y0:y1,x0:x1]
            if not np.any(mask):continue
            yy,xx=np.mgrid[y0:y1,x0:x1].astype(np.float32)
            u=(xx-cx)/rx;v=(yy-cy)/ry
            # Taper the top of a sliding bead into a teardrop.
            u=u*(1+.16*np.clip(-v,0,1));rad=u*u+v*v
            cap=np.sqrt(np.maximum(1-rad,0));active=rad<1
            if not np.any(active):continue
            normal=np.stack([u[active],v[active],-np.maximum(cap[active],.001)],-1)
            rays=np.broadcast_to([0.,0.,1.],normal.shape)
            inside,_=snell(rays,normal,1.,self.ior)
            # Project the curved interface's transmitted direction onto an
            # effective background plane. Bounded approximation, not ray traced GI.
            shift=self.strength*r*inside[:,:2]/np.maximum(inside[:,2,None],.15)
            mx=xx.copy();my=yy.copy();mx[active]+=shift[:,0];my[active]+=shift[:,1]
            warped=cv.remap(bgr,mx,my,cv.INTER_LINEAR,borderMode=cv.BORDER_REFLECT_101).astype(np.float32)/255
            rim=(.0204+.9796*(1-cap)**5)*active
            highlight=np.exp(-((u+.42)/.24)**2-((v+.48)/.12)**2)*active
            glint=np.exp(-((u-.38)/.19)**2-((v-.43)/.16)**2)*active
            shade=np.clip(.87+.16*cap-.28*np.exp(-((v-.82)/.12)**2),.42,1)
            reflected=np.array([.92,.76,.49],np.float32)
            optical=warped*shade[...,None]*(1-rim[...,None]*.7)+rim[...,None]*reflected*.72
            optical+=highlight[...,None]*np.array([.75,.91,1.],np.float32)*.65+glint[...,None]*np.array([1.,.55,.18],np.float32)*.35
            alpha=np.clip((1-np.sqrt(rad))*min(rx,ry),0,1)*mask
            roi=result[y0:y1,x0:x1]
            roi[:]=np.rint(np.clip(roi.astype(np.float32)*(1-alpha[...,None])+optical*255*alpha[...,None],0,255)).astype(np.uint8)
        return result
