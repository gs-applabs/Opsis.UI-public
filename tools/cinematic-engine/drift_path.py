"""Bounded drift trajectories for existing meshes and sprites.

Analytic authored air fields or existing nonlinear shallow-water velocity
samples drive passive props by first-order drag. This is one-way transport;
no new rigid contact engine, fluid feedback or meteorological solver.
"""
import math
import numpy as np
from actor_path import scalar
from actor_group import vector,cap

class DriftPath:
    def __init__(self,settings,duration,*,water=None,near=.15):
        keys={'kind','position','velocity','wind','center','circulation','core','lift','gravity','drag','rate','spin_axis','spin_turns','max_speed'}
        if not isinstance(settings,dict) or set(settings)-keys:raise ValueError('invalid drift options')
        kind=settings.get('kind','wind')
        if kind not in ('wind','vortex','water'):raise ValueError('invalid drift kind')
        if (kind=='water')!=(water is not None):raise ValueError('water drift requires named nonlinear water field')
        self.duration=scalar(duration,.1,120,'duration')
        near=max(.15,scalar(near,.001,100,'near plane'))
        pos=vector(settings['position'],'drift start');vel=vector(settings.get('velocity',[0,0,0]),'drift velocity')
        wind=vector(settings.get('wind',[0,0,0]),'wind')
        center=vector(settings.get('center',[0,0,5]),'vortex center')
        circulation=scalar(settings.get('circulation',3),-30,30,'circulation')
        core=scalar(settings.get('core',.5),.05,20,'vortex core')
        lift=scalar(settings.get('lift',0),-10,10,'lift')
        gravity=scalar(settings.get('gravity',0),0,20,'gravity')
        drag=scalar(settings.get('drag',2),.01,30,'drag')
        speed=scalar(settings.get('max_speed',20),.1,50,'speed')
        rate=settings.get('rate',30)
        if type(rate) is not int or not 15<=rate<=60:raise ValueError('invalid drift sample rate')
        if kind=='water' and (gravity or lift or any(k in settings for k in ('wind','center','circulation','core'))):
            raise ValueError('water drift uses source velocity and surface height, not air fields')
        axis=vector(settings.get('spin_axis',[0,1,0]),'spin axis')
        if np.linalg.norm(axis)<1e-8:raise ValueError('invalid spin axis')
        self.axis=axis/np.linalg.norm(axis);self.turns=settings.get('spin_turns',0)
        if type(self.turns) is not int or abs(self.turns)>120:raise ValueError('invalid spin turns')
        self.wheel_radius=None
        self.steps=math.ceil(self.duration*.5*rate);self.dt=self.duration*.5/self.steps
        if self.steps>3600:raise ValueError('drift cache budget')
        if np.linalg.norm(vel)>speed:raise ValueError('initial drift exceeds speed budget')
        if kind=='water':
            # Input is source-world X,Z, and Y is freeboard above the water.
            # The existing wave mesh uses the same fixed world-to-camera axes.
            field,offset,scale=water
            offset=np.asarray(offset,float)
            if not np.isfinite(scale) or scale<=0 or offset.shape!=(3,) or not np.isfinite(offset).all():raise ValueError('invalid water source transform')
            if field.playback!='pingpong' or abs(field.duration-self.duration)>1e-8:
                raise ValueError('water drift requires matching periodic pingpong water playback')
            freeboard=float(pos[1])
            if not 0<=freeboard<=5 or abs(vel[1])>1e-8:raise ValueError('water drift freeboard/velocity')
        def check(p):
            if not np.isfinite(p).all() or np.max(np.abs(p))>110:raise ValueError('drift leaves authored domain')
            if kind=='water':
                if not 0<=p[0]<=field.width or not 0<=p[2]<=field.length:raise ValueError('drift leaves water domain')
            elif p[2]<=near:raise ValueError('drift crosses near plane')
        def camera(p,t):
            if kind!='water':return p.copy()
            if field.water_depth(p[0],p[2],t)<=1e-6:
                raise ValueError('floating drift enters dry shoreline')
            y,_,_=field.sample(p[0],p[2],t)
            out=np.array([p[0],float(y)+freeboard,p[2]])*np.array([-1.,-1.,1.])*scale+offset
            if out[2]<=near or not np.isfinite(out).all():raise ValueError('water drift crosses near plane')
            return out
        def flow(p,t):
            if kind=='water':
                u=field.flow_velocity(p[0],p[2],t)
                return np.array([u[0],0.,u[1]])
            out=wind.copy()
            # Camera-space +Y is down. Authored lift applies to both air
            # fields, not just vortices; water retains its surface constraint.
            out[1]-=lift
            if kind=='vortex':
                x,z=p[[0,2]]-center[[0,2]]
                # Regularized tangential velocity; no singular core.
                factor=circulation/(core*core+x*x+z*z)
                out+=np.array([-z*factor,0.,x*factor])
            return out
        check(pos);cache=[camera(pos,0)];world=[pos.copy()]
        decay=math.exp(-drag*self.dt);gain=-math.expm1(-drag*self.dt)
        for i in range(self.steps):
            t=i*self.dt
            target=flow(pos,t)+np.array([0.,gravity/drag,0.])
            # Analytic frozen-field relaxation, bounded actual speeds.
            end=vel*decay+target*gain
            if not np.isfinite(end).all() or np.linalg.norm(end)>speed:raise ValueError('drift velocity exceeds budget')
            displacement=target*self.dt+(vel-target)*gain/drag
            pos=pos+displacement;vel=end
            check(pos);world.append(pos.copy());cache.append(camera(pos,(i+1)*self.dt))
        self.cache=np.stack(cache);self.world=np.stack(world)

    def pose(self,t):
        if not math.isfinite(t):raise ValueError('invalid drift time')
        p=t%self.duration;f=min(p,self.duration-p)/self.dt
        i=min(int(f),self.steps-1);a=np.clip(f-i,0,1)
        pos=self.cache[i]*(1-a)+self.cache[i+1]*a
        angle=2*np.pi*self.turns*(p/self.duration)
        x,y,z=self.axis;K=np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
        R=np.eye(3)+math.sin(angle)*K+(1-math.cos(angle))*(K@K)
        return pos,R
