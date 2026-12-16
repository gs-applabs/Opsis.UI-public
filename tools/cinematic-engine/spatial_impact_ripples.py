"""Impact-driven rings emitted by the existing metric 3D spray events.

Circular waves travel in the authored horizontal impact plane and are
perspective projected into the photographic plate. The wave speed and
attenuation are authored shallow-water approximations, not measured CFD.
"""
import math
import cv2 as cv
import numpy as np
from water_spray import _mask
from spatial_water_spray import SpatialWaterSpray


class SpatialImpactRipples:
    def __init__(self, spray, mask, offset=(0,0), *, speed=.6, lifetime=.85,
                 opacity=.5, wavelength=.08):
        if not isinstance(spray,SpatialWaterSpray):raise ValueError('3D spray required')
        self.mask=_mask(mask);self.h,self.w=self.mask.shape
        self.offset=np.asarray(offset,dtype=float)
        if self.offset.shape!=(2,) or not np.isfinite(self.offset).all() or np.any(np.abs(self.offset)>4096):
            raise ValueError('invalid spray ROI offset')
        for v,lo,hi in ((speed,.05,3.),(lifetime,.1,3.),(opacity,0,1),(wavelength,.01,.5)):
            if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:
                raise ValueError('invalid impact ripple options')
        self.duration=spray.duration
        if lifetime>=self.duration*.5:raise ValueError('ripple lifetime must be shorter than half the clip')
        self.speed=speed;self.lifetime=lifetime;self.opacity=opacity;self.wavelength=wavelength
        events=spray.impact_events()
        self.centers=events['positionM'].copy()
        self.phases=events['phaseSeconds'].copy()
        self.strength=np.clip(events['velocityMPerS'][:,1]/3,0,1)*spray.size[events['indices']]
        self.focal=spray.focal;self.origin=spray.centre+self.offset
        angles=np.arange(64)*2*np.pi/64
        self.circle=np.column_stack([np.cos(angles),np.zeros_like(angles),np.sin(angles)])
        # A ring must not intersect the near plane. Truncate the visible
        # lifetime for events close to the camera, with fade to zero.
        self.end=np.minimum(lifetime,np.maximum((self.centers[:,2]-.15)/speed,0)*.95)
        self.end=np.minimum(self.end,self.duration*.45)
        if len(self.centers) and not np.isfinite(self.centers).all():raise ValueError('invalid impact positions')

    def fields(self,t):
        if not math.isfinite(t):raise ValueError('invalid ripple time')
        age=(t%self.duration-self.phases)%self.duration
        active=np.flatnonzero((age<self.end)&(self.end>0))
        light=np.zeros((self.h,self.w),np.uint8);dark=np.zeros_like(light)
        for i in active:
            a=age[i];radius=self.speed*a
            fade=np.sin(np.pi*a/self.end[i])**2
            amplitude=float(np.clip(self.strength[i]*fade*self.opacity,0,1))
            if amplitude<.005:continue
            # Adjacent crest/trough from one impact, with the same phase.
            for canvas,delta,weight in ((light,0.,1.),(dark,-self.wavelength*.5,.6)):
                rad=radius+delta
                if rad<=0:continue
                xyz=self.centers[i]+rad*self.circle
                if np.any(xyz[:,2]<=.15):continue
                xy=self.origin+self.focal*xyz[:,:2]/xyz[:,2,None]
                if (xy[:,0].max()<-3 or xy[:,0].min()>self.w+3 or
                    xy[:,1].max()<-3 or xy[:,1].min()>self.h+3):continue
                # Clip only the integer drawing coordinates, not the physical state.
                points=np.rint(np.clip(xy,-1e6,1e6)*16).astype(np.int32)
                # Max-combine intersections without allocating a frame per event.
                lo=np.maximum(np.floor(xy.min(axis=0)).astype(np.int64)-3,0)
                hi=np.minimum(np.ceil(xy.max(axis=0)).astype(np.int64)+4,[self.w,self.h])
                if np.any(hi<=lo):continue
                x,y=lo;w,h=hi-lo
                tile=np.zeros((h,w),np.uint8)
                local=(points-lo.astype(np.int32)*16).astype(np.int32)
                cv.polylines(tile,[local],True,int(round(amplitude*weight*255)),1,cv.LINE_AA,shift=4)
                region=canvas[y:y+h,x:x+w]
                np.maximum(region,tile,out=region)
        return (light.astype(np.float32)/255)*self.mask,(dark.astype(np.float32)/255)*self.mask

    def apply(self,bgr,t,duration):
        if bgr.shape!=(*self.mask.shape,3) or bgr.dtype!=np.uint8 or duration!=self.duration:
            raise ValueError('invalid spatial ripple target')
        light,dark=self.fields(t)
        out=bgr.astype(np.float32)*(1-.18*dark[...,None])+light[...,None]*np.array([28,25,20],np.float32)
        return np.rint(out).clip(0,255).astype(np.uint8)
