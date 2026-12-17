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
        if not isinstance(settings,dict) or set(settings)-{'kind','anchor','axis','direction','amplitude','cycles','waves','gust','phase','crosswind','crosswind_phase'}:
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
        self.cross_direction=np.cross(self.axis,self.direction)
        self.crosswind=scalar(settings.get('crosswind',0),0,.6,'crosswind ratio')
        self.crosswind_phase=scalar(settings.get('crosswind_phase',.25),0,1,'crosswind phase')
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
        return self._fields(t,0.)

    def _fields(self,t,phase_offset):
        if not math.isfinite(t):raise ValueError('invalid wind time')
        p=2*np.pi*((t%self.duration)/self.duration+self.phase+phase_offset)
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
        displacement=offset[:,None]*self.direction
        gradient=slope[:,None]*self.direction
        if self.crosswind:
            co,cs=self._fields(t,self.crosswind_phase)
            # Normalize the combined displacement budget. Both directions
            # remain transverse to the same fixed anchor axis.
            norm=math.sqrt(1+self.crosswind*self.crosswind)
            displacement=(displacement+self.crosswind*co[:,None]*self.cross_direction)/norm
            gradient=(gradient+self.crosswind*cs[:,None]*self.cross_direction)/norm
        out=v+displacement
        # J = I + gradient*a^T; gradient dot a = 0. Exact inverse
        # transpose I - a*gradient^T, even for the two-axis shear.
        n=None
        if normals is not None:
            n=np.asarray(normals,float)
            n=n-np.sum(n*gradient,axis=1,keepdims=True)*self.axis
            n=n/np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1e-12)
        if material.tangents is not None:
            tangents=material.tangents.copy()
            xyz=tangents[:,:3]
            xyz=xyz+(xyz@self.axis)[:,None]*gradient
            if n is not None:xyz-=n*np.sum(xyz*n,axis=1,keepdims=True)
            lengths=np.linalg.norm(xyz,axis=1,keepdims=True)
            if np.any(lengths<1e-10):raise ValueError('degenerate wind tangent')
            tangents[:,:3]=xyz/lengths
            material=replace(material,tangents=tangents)
        return out,n,material
