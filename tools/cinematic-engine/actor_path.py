"""Reusable closed camera-space paths for existing GLB, mesh and sprite actors.

Closed Catmull-Rom curves, arc-length lookup, orientation and wheel phase.
No autonomous steering, collision avoidance or procedural skeletal rig.
Coordinate convention: +Y down, +Z forward; models authored facing +Z.
"""
import math
import numpy as np
from dataclasses import replace

def scalar(v,lo,hi,label):
    if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:raise ValueError('invalid '+label)
    return float(v)

def _interior_roots(coefficients):
    """Real stationary points in one segment; coefficients in ascending order."""
    coefficients=np.trim_zeros(np.asarray(coefficients,dtype=float),'b')
    if len(coefficients)<2:return []
    roots=np.polynomial.polynomial.polyroots(coefficients)
    return [float(r.real) for r in roots if abs(r.imag)<=1e-8 and 0<r.real<1]


def _validate_continuous_path(points, heading):
    # A sampled admission can miss a cubic extremum or a zero derivative.
    # Check exact coordinate extrema and minima of squared tangent norm.
    for i in range(len(points)):
        a,b,c,d=(points[(i+j)%len(points)] for j in (-1,0,1,2))
        coefficients=.5*np.stack((2*b,-a+c,2*a-5*b+4*c-d,-a+3*b-3*c+d))
        derivative=coefficients[1:]*np.arange(1,4)[:,None]
        for axis in range(3):
            u=[0.,1.,*_interior_roots(derivative[:,axis])]
            values=np.polynomial.polynomial.polyval(u,coefficients[:,axis])
            if not np.isfinite(values).all() or np.max(np.abs(values))>110 or (axis==2 and np.min(values)<=.15):
                raise ValueError('path overshoot or near-plane crossing')
        for axes,threshold in (([0,1,2],1e-7),([0,2],1e-6)):
            if len(axes)==2 and not heading:continue
            velocity=derivative[:,axes]
            squared=np.zeros(5)
            for v in velocity.T:
                product=np.polynomial.polynomial.polymul(v,v)
                squared[:len(product)]+=product
            u=[0.,1.,*_interior_roots(np.polynomial.polynomial.polyder(squared))]
            values=np.polynomial.polynomial.polyval(u,velocity)
            # Evaluate the derivative directly to avoid cancellation in the quartic.
            if np.any(np.linalg.norm(values,axis=0)<threshold):
                raise ValueError('stationary tangent or undefined horizontal heading')


class ActorPath:
    def __init__(self,settings,duration):
        if not isinstance(settings,dict) or set(settings)-{'points','cycles','kind','heading','bob','bob_cycles','phase','wheel_radius','wheel_axis','wheel_pivot'}:
            raise ValueError('invalid actor path options')
        self.kind=settings.get('kind','object')
        if self.kind not in ('vehicle','human','animal','object'):raise ValueError('invalid actor kind')
        self.duration=scalar(duration,.1,120,'duration')
        points=settings.get('points')
        if not isinstance(points,list) or not 4<=len(points)<=64 or any(not isinstance(p,list) or len(p)!=3 for p in points):
            raise ValueError('4..64 closed-path camera-space points required')
        self.points=np.array([[scalar(v,-100,100,'path coordinate') for v in p] for p in points])
        if np.any(self.points[:,2]<=.15) or np.any(np.linalg.norm(self.points-np.roll(self.points,1,axis=0),axis=1)<.01):
            raise ValueError('duplicate points or path behind near plane')
        self.cycles=settings.get('cycles',1);self.bob_cycles=settings.get('bob_cycles',2)
        if any(type(n) is not int or not 1<=n<=120 for n in (self.cycles,self.bob_cycles)):raise ValueError('invalid path cycles')
        self.phase=scalar(settings.get('phase',0),0,1,'phase')
        self.heading=settings.get('heading',True)
        if type(self.heading) is not bool:raise ValueError('invalid heading flag')
        self.bob=scalar(settings.get('bob',0),0,.3,'bob')
        self.wheel_radius=None
        if 'wheel_radius' in settings:
            if self.kind!='vehicle':raise ValueError('wheel motion requires vehicle kind')
            self.wheel_radius=scalar(settings['wheel_radius'],.01,5,'wheel radius')
            self.wheel_axis=np.asarray(settings.get('wheel_axis',[1,0,0]),float)
            self.wheel_pivot=np.asarray(settings.get('wheel_pivot',[0,0,0]),float)
            if any(v.shape!=(3,) or not np.isfinite(v).all() for v in (self.wheel_axis,self.wheel_pivot)) or np.linalg.norm(self.wheel_axis)<1e-8:raise ValueError('invalid wheel transform')
            self.wheel_axis/=np.linalg.norm(self.wheel_axis)
        elif 'wheel_axis' in settings or 'wheel_pivot' in settings:raise ValueError('wheel geometry requires radius')
        _validate_continuous_path(self.points,self.heading)
        u=np.linspace(0,len(self.points),len(self.points)*64+1)
        xyz,tangent=self._curve(u)
        # Admission includes cubic overshoot, not just control points.
        if np.min(xyz[:,2])<=.15 or np.max(np.abs(xyz))>110 or np.any(np.linalg.norm(tangent,axis=1)<1e-7):raise ValueError('path overshoot or stationary tangent')
        if self.heading and np.any(np.linalg.norm(tangent[:,[0,2]],axis=1)<1e-6):raise ValueError('heading needs horizontal tangent')
        self.u=u;self.distance=np.r_[0,np.cumsum(np.linalg.norm(np.diff(xyz,axis=0),axis=1))]
        self.length=float(self.distance[-1])
        if self.length/self.duration*self.cycles>100:raise ValueError('actor speed budget')
        # Exact periodic wheel orientation requires integer turns over one loop.
        self.turns=None
        if self.wheel_radius is not None:
            exact=self.length*self.cycles/(2*np.pi*self.wheel_radius)
            self.turns=max(1,round(exact))
            if abs(self.turns-exact)/exact>.05:raise ValueError('wheel loop mismatch: adjust path or radius within 5 percent')

    def _curve(self,u):
        u=np.asarray(u,float)%len(self.points);i=np.floor(u).astype(int);s=(u-i)[...,None];n=len(self.points)
        a,b,c,d=(self.points[(i+j)%n] for j in (-1,0,1,2))
        A=2*b;B=-a+c;C=2*a-5*b+4*c-d;D=-a+3*b-3*c+d
        return .5*(A+B*s+C*s*s+D*s*s*s),.5*(B+2*C*s+3*D*s*s)

    def travel_distance(self,t):
        """Unwrapped constant-speed path distance (excluding cosmetic bob)."""
        if not math.isfinite(t):raise ValueError('invalid actor time')
        return (t/self.duration)*self.length*self.cycles

    def pose(self,t):
        if not math.isfinite(t):raise ValueError('invalid actor time')
        p=(t%self.duration)/self.duration
        distance=((p*self.cycles+self.phase)%1)*self.length
        u=np.interp(distance,self.distance,self.u)
        pos,tangent=self._curve(u)
        pos=pos.copy();pos[1]+=self.bob*math.sin(2*np.pi*self.bob_cycles*p)
        angle=math.atan2(tangent[0],tangent[2]) if self.heading else 0.
        c,s=math.cos(angle),math.sin(angle)
        R=np.array([[c,0,s],[0,1,0],[-s,0,c]])
        if self.turns is not None:
            a=2*np.pi*((p*self.turns+self.phase*self.turns/self.cycles)%1)
            x,y,z=self.wheel_axis;K=np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
            spin=np.eye(3)+math.sin(a)*K+(1-math.cos(a))*(K@K)
            return pos+R@(self.wheel_pivot-spin@self.wheel_pivot),R@spin
        return pos,R

def transform_actor(path,t,v,normals,material):
    pos,R=path.pose(t);v=np.asarray(v)@R.T
    normals=None if normals is None else np.asarray(normals)@R.T
    if material.tangents is not None:
        tangents=material.tangents.copy();tangents[:,:3]=tangents[:,:3]@R.T
        material=replace(material,tangents=tangents)
    return v,normals,material,pos
