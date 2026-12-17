"""Shared authored vehicle body and articulated wheel pose bindings.

Reuse ActorPath arc-length and periodic wheel rotation admission. Steering
is a curvature-derived kinematic approximation, suspension is cosmetic. Optional per-wheel travelled-distance tables model
kinematic differential spin, not a tire-contact or rigid-body solver.
"""
import math
import numpy as np
from actor_path import ActorPath,scalar
from actor_group import vector

class VehicleRig:
    def __init__(self,settings,duration):
        if not isinstance(settings,dict) or set(settings)-{'path','wheelbase','steer_limit_deg','wheels','spin_model'}:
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
        self.spin_model=settings.get('spin_model','body_distance')
        if self.spin_model not in ('body_distance','wheel_distance'):
            raise ValueError('invalid wheel spin model')
        self.wheels={}
        self.wheel_tracks={}
        if self.spin_model=='wheel_distance':
            # Sample one body circuit in arc-length order, including authored
            # path phase. All wheels share its actual centre and heading.
            self._wheel_progress=np.linspace(0,1,4097)
            distance=((self._wheel_progress+self.body.phase)%1)*self.body.length
            u=np.interp(distance,self.body.distance,self.body.u)
            xyz,tangent=self.body._curve(u)
            direction=tangent[:,[0,2]]
            direction/=np.linalg.norm(direction,axis=1,keepdims=True)
            self._axle_forward=direction
            self._axle_right=np.column_stack([direction[:,1],-direction[:,0]])
            self._axle_path=xyz[:,[0,2]]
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
            if self.spin_model=='body_distance':
                wheel=ActorPath({**path,'wheel_radius':w['radius'],'wheel_axis':axis.tolist(),'wheel_pivot':[0,0,0]},duration)
            else:
                radius=scalar(w['radius'],.01,5,'wheel radius')
                if np.linalg.norm(axis)<1e-8:raise ValueError('invalid wheel axis')
                axis=axis/np.linalg.norm(axis)
                points=self._axle_path+center[0]*self._axle_right+center[2]*self._axle_forward
                steps=np.diff(points,axis=0)
                lengths=np.linalg.norm(steps,axis=1)
                midpoint=self._axle_forward[:-1]+self._axle_forward[1:]
                # Reject degenerate/reversing wheel-centre tracks instead of
                # manufacturing forward spin on impossible tight corners.
                if np.any(lengths<1e-9) or np.any(np.sum(steps*midpoint,axis=1)<=0):
                    raise ValueError('wheel centre track reverses or stalls')
                cumulative=np.r_[0,np.cumsum(lengths)]
                exact=float(cumulative[-1])*self.body.cycles/(2*np.pi*radius)
                turns=max(1,round(exact))
                if not np.isfinite(exact) or abs(turns-exact)/exact>.05:
                    raise ValueError('wheel-distance loop mismatch: adjust wheel radius or path within 5 percent')
                self.wheel_tracks[name]=(cumulative/cumulative[-1],turns,axis)
                wheel=None
            self.wheels[name]=(center,wheel,steer,amplitude,cycles,phase)

    def wheel_spin(self,name,t):
        """Periodic Rodrigues rotation from each wheel's own centre travel."""
        fractions,turns,axis=self.wheel_tracks[name]
        progress=((t%self.duration)/self.duration)*self.body.cycles
        laps=math.floor(progress)
        travelled=(laps+np.interp(progress-laps,self._wheel_progress,fractions))/self.body.cycles
        angle=2*np.pi*((travelled*turns)%1)
        x,y,z=axis
        K=np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
        return np.eye(3)+math.sin(angle)*K+(1-math.cos(angle))*(K@K)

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
        if wheel is None:spin=rig.wheel_spin(self.name,t)
        else:
            _,wheel_R=wheel.pose(t);spin=R.T@wheel_R
        k=rig.curvature(t) if steer else 0.
        # Wheel-specific angle for lateral axle position; clamp to authored
        # visual limit. No claim of exact no-slip differential wheel speeds.
        yaw=np.clip(math.atan2(rig.wheelbase*k,max(.05,1-center[0]*k)),-rig.limit,rig.limit)
        c,s=math.cos(yaw),math.sin(yaw)
        steering=np.array([[c,0,s],[0,1,0],[-s,0,c]])
        return pos+R@center,R@steering@spin
