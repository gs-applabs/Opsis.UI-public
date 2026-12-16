"""Authorable directional-light track for existing CPU/Vulkan PBR shadows.

Light direction and exposure vary per frame; this is a single directional
source approximation, not point-light transport, local irradiance or GI.
"""
import math
import numpy as np
from actor_path import scalar
from actor_group import vector

def unit(v):
    n=np.linalg.norm(v)
    if n<1e-8:raise ValueError('degenerate light direction')
    return v/n

class SceneLightTrack:
    def __init__(self,settings,phenomena,duration,base_exposure):
        if not isinstance(settings,dict) or set(settings)-{'base_direction','orbit_axis','orbit_degrees','cycles','sources'}:
            raise ValueError('invalid light track options')
        self.base=unit(vector(settings.get('base_direction',[-.5,-.7,-1]),'light direction'))
        self.axis=unit(vector(settings.get('orbit_axis',[0,1,0]),'orbit axis'))
        self.angle=math.radians(scalar(settings.get('orbit_degrees',0),0,90,'light swing'))
        self.cycles=settings.get('cycles',1)
        if type(self.cycles) is not int or not 1<=self.cycles<=60:raise ValueError('invalid light cycles')
        self.duration=scalar(duration,.1,120,'duration')
        self.exposure=scalar(base_exposure,.001,16,'base exposure')
        raw=settings.get('sources',[])
        if not isinstance(raw,list) or len(raw)>8:raise ValueError('light source budget')
        self.sources=[]
        for item in raw:
            if not isinstance(item,dict) or set(item)!={'source','direction','weight','exposure_gain'}:
                raise ValueError('invalid phenomenon light source')
            ident=item['source']
            if not isinstance(ident,str) or ident not in phenomena:raise ValueError('unknown light source')
            effect=phenomena[ident]
            effect.light_signal(0) # validate luminous source, no render/QA
            direction=unit(vector(item['direction'],'source direction'))
            weight=scalar(item['weight'],0,.8,'source direction weight')
            gain=scalar(item['exposure_gain'],0,4,'source exposure gain')
            self.sources.append((effect,direction,weight,gain))
        # Bound aggregate direction influence to avoid cancellation and flips.
        if sum(w for _,_,w,_ in self.sources)>.8:raise ValueError('combined light direction weight exceeds .8')
        if self.exposure*(1+sum(g for _,_,_,g in self.sources))>16:raise ValueError('combined light exposure budget')

    def sample(self,t):
        if not math.isfinite(t):raise ValueError('invalid light time')
        p=(t%self.duration)/self.duration
        a=self.angle*math.sin(2*np.pi*self.cycles*p)
        axis=self.axis;base=self.base
        base=base*math.cos(a)+np.cross(axis,base)*math.sin(a)+axis*np.dot(axis,base)*(1-math.cos(a))
        delta=np.zeros(3);gain=0.
        for effect,direction,w,g in self.sources:
            signal=float(np.clip(effect.light_signal((p*effect.cycles)%1),0,1))
            delta+=w*signal*direction;gain+=g*signal
        return unit(base+delta),self.exposure*(1+gain)
