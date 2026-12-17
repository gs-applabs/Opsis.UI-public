"""Projected obstacle wakes along the existing authored water flow coordinates.
Not a coupled fluid/solid solver: stationary solid geometry is explicitly masked.
"""
import math
import numpy as np


class ObstacleWake:
    def __init__(self,drive,mask,obstacles,*,cycles=None,opacity=.65):
        mask=np.asarray(mask,np.float32)
        if mask.ndim!=2 or min(mask.shape)<2 or mask.shape!=drive.mask.shape or not np.isfinite(mask).all() or np.any((mask<0)|(mask>drive.mask+1e-6)) or not np.any(mask>0):
            raise ValueError('wake mask must lie within visible named water')
        if not isinstance(obstacles,list) or not 1<=len(obstacles)<=8:raise ValueError('one to eight authored obstacles required')
        cycles=drive.cycles if cycles is None else cycles
        if type(cycles) is not int or not 1<=cycles<=120 or type(opacity) not in (int,float) or not math.isfinite(opacity) or not 0<=opacity<=1:
            raise ValueError('invalid wake cycles or opacity')
        self.drive=drive;self.mask=mask.copy();self.cycles=cycles;self.opacity=opacity;self.obstacles=[]
        h,w=mask.shape
        for item in obstacles:
            if not isinstance(item,dict) or set(item)!={'center','radius'}:raise ValueError('invalid obstacle definition')
            p=np.asarray(item['center'],float);r=item['radius']
            if p.shape!=(2,) or not np.isfinite(p).all() or np.any((p<0)|(p>1)) or type(r) not in (int,float) or not math.isfinite(r) or not .005<=r<=.2:
                raise ValueError('invalid obstacle center or radius')
            x,y=np.rint(p*[w-1,h-1]).astype(int)
            if drive.mask[y,x]>.01:raise ValueError('solid center must be excluded from water mask')
            self.obstacles.append((float(drive.along[y,x]),float(drive.cross[y,x]),float(r)))

    def fields(self,t,duration):
        if not math.isfinite(t) or not math.isfinite(duration) or duration<=0:raise ValueError('invalid wake time')
        # Legacy authored/static drives expose coordinates but no phase clock.
        # Only a drive with an actual wheel must supply the coupled clock.
        clock=getattr(self.drive,'flow_phase',None)
        if callable(clock):
            p=clock(t,duration)
        elif getattr(self.drive,'wheel_drive',None) is None:
            p=t%duration/duration
        else:
            raise ValueError('coupled wake requires water phase clock')
        detail=np.zeros_like(self.mask);foam=np.zeros_like(self.mask)
        for origin,side,r in self.obstacles:
            s=self.drive.along-origin;c=np.abs(self.drive.cross-side)
            downstream=np.maximum(s-r*.5,0)
            width=r*.7+.25*downstream
            env=(1-np.exp(-downstream/max(r,.005)))*np.exp(-downstream/(6*r))
            flanks=np.exp(-((c-width)/(r*.6+.1*downstream))**2)
            a=2*np.pi*(downstream/(2*r)-self.cycles*p)
            b=2*np.pi*(downstream/(3*r)+c/r-(self.cycles+1)*p)
            weight=env*flanks
            detail+=weight*(.7*np.sin(a)+.3*np.sin(b))
            foam=np.maximum(foam,weight*np.clip((np.cos(a)+np.cos(b))*.5,0,1)*.5)
        return np.clip(detail,-1,1)*self.mask,foam*self.mask

    def apply(self,bgr,t,duration):
        if bgr.shape!=(*self.mask.shape,3) or bgr.dtype!=np.uint8:raise ValueError('invalid wake target')
        detail,foam=self.fields(t,duration);a=foam[...,None]*self.opacity
        source=np.clip(bgr.astype(np.float32)+detail[...,None]*self.opacity*24,0,255)
        out=np.rint(source*(1-a)+np.array([220,232,238],np.float32)*a).clip(0,255).astype(np.uint8)
        return np.where(self.mask[...,None]>0,out,bgr)
