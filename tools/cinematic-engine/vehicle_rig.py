"""Shared authored vehicle body and articulated wheel pose bindings.

Reuse ActorPath arc-length and periodic wheel rotation admission. Steering
is a curvature-derived kinematic approximation, suspension is cosmetic,
not a new vehicle rigid-body solver or tire-contact simulation.
"""
import math
import numpy as np
from actor_path import ActorPath,scalar
from actor_group import vector

class VehicleRig:
    def __init__(self,settings,duration):
        if not isinstance(settings,dict) or set(settings)-{'path','wheelbase','steer_limit_deg','wheels'}:
            raise ValueError('invalid vehicle rig options')
        path=settings['path']
        if not isinstance(path,dict) or set(path)&{'wheel_radius','wheel_axis','wheel_pivot'}:
            raise ValueError('vehicle body path cannot have wheel spin')
        path=dict(path);path['kind']='vehicle'
        if path.get('heading',True) is not True:raise ValueError('vehicle needs path heading')
        self.body=ActorPath(path,duration)
        if np.ptp(self.body.points[:,1])>1e-6:raise ValueError('vehicle rig requires planar road path')
        self.duration=duration;self.speed=self.body.length*self.body.cycles/duration
        self.wheelbase=scalar(settings['wheelbase'],.1,20,'wheelbase')
        self.limit=math.radians(scalar(settings.get('steer_limit_deg',35),1,60,'steer limit'))
        raw=settings['wheels']
        if not isinstance(raw,dict) or not 2<=len(raw)<=12:raise ValueError('2..12 wheel parts required')
        self.wheels={}
        for name,w in raw.items():
            if not isinstance(name,str) or not name or name=='body' or not isinstance(w,dict) or set(w)-{'center','radius','axis','steer','suspension','suspension_cycles','suspension_phase'}:
                raise ValueError('invalid wheel part')
            center=vector(w['center'],'wheel center')
            axis=vector(w.get('axis',[1,0,0]),'wheel axis')
            steer=w.get('steer',False)
            if type(steer) is not bool:raise ValueError('invalid steering flag')
            amplitude=scalar(w.get('suspension',0),0,.3,'suspension amplitude')
            cycles=w.get('suspension_cycles',4)
            if type(cycles) is not int or not 1<=cycles<=120:raise ValueError('invalid suspension cycles')
            phase=scalar(w.get('suspension_phase',0),0,1,'suspension phase')
            # Same path and wheel admission as the existing independent actor,
            # with a local origin so the rig can apply the wheel centre itself.
            wheel=ActorPath({**path,'wheel_radius':w['radius'],'wheel_axis':axis.tolist(),'wheel_pivot':[0,0,0]},duration)
            self.wheels[name]=(center,wheel,steer,amplitude,cycles,phase)

    def curvature(self,t):
        # Finite difference of path yaw over a small, fixed arc interval.
        eps=min(.02,self.duration/(self.body.cycles*512))
        _,a=self.body.pose(t-eps);_,b=self.body.pose(t+eps)
        fa=a[:,2];fb=b[:,2]
        delta=math.atan2(fa[2]*fb[0]-fa[0]*fb[2],float(fa@fb))
        return delta/(2*eps*self.speed)

    def part(self,name):
        if name!='body' and name not in self.wheels:raise ValueError('unknown vehicle part')
        return VehiclePart(self,name)

class VehiclePart:
    def __init__(self,rig,name):
        self.rig=rig;self.name=name;self.wheel_radius=None

    def pose(self,t):
        rig=self.rig;pos,R=rig.body.pose(t)
        if self.name=='body':return pos,R
        center,wheel,steer,amp,cycles,phase=rig.wheels[self.name]
        center=center.copy()
        center[1]+=amp*math.sin(2*np.pi*(cycles*(t%rig.duration)/rig.duration+phase))
        _,wheel_R=wheel.pose(t);spin=R.T@wheel_R
        k=rig.curvature(t) if steer else 0.
        # Wheel-specific angle for lateral axle position; clamp to authored
        # visual limit. No claim of exact no-slip differential wheel speeds.
        yaw=np.clip(math.atan2(rig.wheelbase*k,max(.05,1-center[0]*k)),-rig.limit,rig.limit)
        c,s=math.cos(yaw),math.sin(yaw)
        steering=np.array([[c,0,s],[0,1,0],[-s,0,c]])
        return pos+R@center,R@steering@spin
