"""Anchored wind deformation of existing authored static mesh geometry.

Rank-one shear along a normalized bend direction perpendicular to the
anchor axis. Analytic Jacobian preserves orientation/volume and transforms
normals and tangents consistently. Not a cloth or plant structural solver.
"""
import math
import numpy as np
from dataclasses import replace
from actor_path import scalar
from actor_group import vector

PROFILES={
    'tree':(.10,2,1.3,.25),
    'branch':(.16,3,1.8,.35),
    'grass':(.24,4,2.4,.4),
    'flag':(.28,5,4.,.45),
    'cloth':(.18,3,2.5,.35),
    'reeds':(.18,3,1.7,.3),
}

class WindDeform:
    def __init__(self,vertices,settings,duration):
        if not isinstance(settings,dict) or set(settings)-{'kind','anchor','axis','direction','amplitude','cycles','waves','gust','phase'}:
            raise ValueError('invalid wind deformation options')
        kind=settings.get('kind','tree')
        if kind not in PROFILES:raise ValueError('invalid wind profile')
        amp,cycles,waves,gust=PROFILES[kind]
        self.duration=scalar(duration,.1,120,'duration')
        self.anchor=vector(settings.get('anchor',[0,0,0]),'anchor')
        axis=vector(settings.get('axis',[0,-1,0]),'anchor axis')
        direction=vector(settings.get('direction',[1,0,0]),'wind direction')
        if np.linalg.norm(axis)<1e-8:raise ValueError('zero anchor axis')
        self.axis=axis/np.linalg.norm(axis)
        direction-=self.axis*np.dot(direction,self.axis)
        if np.linalg.norm(direction)<1e-8:raise ValueError('wind must be transverse to anchor axis')
        self.direction=direction/np.linalg.norm(direction)
        v=np.asarray(vertices,float)
        if v.ndim!=2 or v.shape[1]!=3 or not 3<=len(v)<=200000 or not np.isfinite(v).all():
            raise ValueError('invalid wind mesh budget')
        q=(v-self.anchor)@self.axis
        extent=float(q.max())
        if not 1e-4<=extent<=100:raise ValueError('invalid wind anchor extent')
        self.extent=extent
        self.s=np.clip(q/extent,0,1)
        self.active=(q>0)&(q<=extent)
        self.amplitude=scalar(settings.get('amplitude',amp),0,.45,'relative amplitude')*extent
        self.cycles=settings.get('cycles',cycles)
        if type(self.cycles) is not int or not 1<=self.cycles<=60:raise ValueError('invalid wind cycles')
        self.waves=scalar(settings.get('waves',waves),0,8,'spatial waves')
        self.gust=scalar(settings.get('gust',gust),0,.8,'gust')
        self.phase=scalar(settings.get('phase',0),0,1,'phase')

    def fields(self,t):
        if not math.isfinite(t):raise ValueError('invalid wind time')
        p=2*np.pi*((t%self.duration)/self.duration+self.phase)
        s=self.s;a=self.cycles*p-2*np.pi*self.waves*s
        # Square envelope anchors position and slope at the fixed edge/base.
        gain=self.amplitude*(1+self.gust*np.sin(p+0.4))/(1+self.gust)
        wave=.7*np.sin(a)+.3*np.sin(2*a+p)
        derivative=-2*np.pi*self.waves*(.7*np.cos(a)+.6*np.cos(2*a+p))
        offset=gain*s*s*wave
        slope=gain*(2*s*wave+s*s*derivative)/self.extent*self.active
        return offset,slope

    def apply(self,t,vertices,normals,material):
        v=np.asarray(vertices,float)
        if v.shape!=(len(self.s),3):raise ValueError('wind topology changed')
        offset,slope=self.fields(t)
        out=v+offset[:,None]*self.direction
        # J = I + slope*d*a^T; d dot a = 0, so inverse transpose
        # is I - slope*a*d^T. No finite differences or topology rebuild.
        n=None
        if normals is not None:
            n=np.asarray(normals,float)
            n=n-slope[:,None]*(n@self.direction)[:,None]*self.axis
            n=n/np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1e-12)
        if material.tangents is not None:
            tangents=material.tangents.copy()
            xyz=tangents[:,:3]
            xyz=xyz+slope[:,None]*(xyz@self.axis)[:,None]*self.direction
            if n is not None:xyz-=n*np.sum(xyz*n,axis=1,keepdims=True)
            lengths=np.linalg.norm(xyz,axis=1,keepdims=True)
            if np.any(lengths<1e-10):raise ValueError('degenerate wind tangent')
            tangents[:,:3]=xyz/lengths
            material=replace(material,tangents=tangents)
        return out,n,material
