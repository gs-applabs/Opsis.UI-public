"""Bounded deterministic group steering for existing actor render bindings.

Formation, cohesion, alignment and separation are integrated offline. Each
accepted linear centre trajectory has swept-sphere clearance against other
members and authored static spheres. Radius describes the author's bounding
sphere, not a mesh-level collision solver. Pingpong reverses the cached motion.
"""
import math
import numpy as np
from actor_path import ActorPath,scalar


def vector(value,label):
    if not isinstance(value,list) or len(value)!=3:raise ValueError('invalid '+label)
    return np.array([scalar(v,-100,100,label) for v in value])


def cap(v,limit):
    return v*np.minimum(1.,limit/np.maximum(np.linalg.norm(v,axis=-1,keepdims=True),1e-12))


def swept_distance(a,b):
    """Minimum distance of relative linear motion on one unit time interval."""
    d=b-a;den=np.sum(d*d,axis=-1)
    t=np.clip(np.divide(-np.sum(a*d,axis=-1),den,out=np.zeros_like(den),where=den>1e-18),0,1)
    return np.linalg.norm(a+t[...,None]*d,axis=-1)


class ActorGroup:
    def __init__(self,settings,duration):
        allowed={'kind','path','offsets','radius','speed','acceleration','neighborhood','obstacles','rate','clearance'}
        if not isinstance(settings,dict) or set(settings)-allowed:raise ValueError('invalid actor group options')
        self.kind=settings.get('kind','flock')
        if self.kind not in ('flock','herd','crowd','convoy'):raise ValueError('invalid group kind')
        self.duration=scalar(duration,.1,120,'duration')
        path_options=settings['path']
        if not isinstance(path_options,dict) or set(path_options)&{'wheel_radius','wheel_axis','wheel_pivot'}:
            raise ValueError('group path cannot carry wheel rotation')
        self.path=ActorPath(path_options,duration)
        raw=settings['offsets']
        if not isinstance(raw,list) or not 2<=len(raw)<=32:raise ValueError('2..32 member offsets required')
        self.offsets=np.stack([vector(p,'member offset') for p in raw])
        n=len(raw);self.count=n
        if self.kind!='flock' and np.any(np.abs(self.offsets[:,1])>1e-9):raise ValueError('ground group offsets must be planar')
        self.radius=scalar(settings.get('radius',.25),.025,5,'member radius')
        self.clearance=scalar(settings.get('clearance',.05),0,2,'clearance')
        separation=2*self.radius+self.clearance
        self.speed=scalar(settings.get('speed',3.),.05,30,'speed')
        acceleration=scalar(settings.get('acceleration',6.),.1,50,'acceleration')
        neighbor=scalar(settings.get('neighborhood',2.),separation,30,'neighborhood')
        rate=settings.get('rate',30)
        if type(rate) is not int or not 15<=rate<=60:raise ValueError('invalid group sample rate')
        steps=math.ceil(self.duration*.5*rate)
        if steps>3600:raise ValueError('group cache budget')
        dt=self.duration*.5/steps
        raw_obs=settings.get('obstacles',[])
        if not isinstance(raw_obs,list) or len(raw_obs)>32:raise ValueError('obstacle budget')
        obs=[];radii=[]
        for item in raw_obs:
            if not isinstance(item,dict) or set(item)!={'center','radius'}:raise ValueError('invalid obstacle')
            obs.append(vector(item['center'],'obstacle center'));radii.append(scalar(item['radius'],.025,30,'obstacle radius'))
        obs=np.asarray(obs,float).reshape(-1,3)
        limit=np.asarray(radii)+self.radius+self.clearance
        ia,ib=np.triu_indices(n,1)
        def targets(t):
            c,R=self.path.pose(t);return c+self.offsets@R.T
        def admissible(old,new):
            if np.any(new[:,2]<.15+self.radius) or np.any(np.abs(new)>110):return False
            if np.any(swept_distance(old[ia]-old[ib],new[ia]-new[ib])<separation-1e-9):return False
            if len(obs) and np.any(swept_distance(old[:,None,:]-obs,new[:,None,:]-obs)<limit-1e-9):return False
            return True
        pos=targets(0);vel=np.zeros_like(pos)
        if not admissible(pos,pos):raise ValueError('initial group clearance violated')
        cache=[pos.copy()];vel_cache=[vel.copy()];limited=0;distance=0.;closest=np.inf
        for i in range(steps):
            target=targets((i+1)*dt)
            desired=cap((target-pos)*2,self.speed)
            delta=pos[:,None,:]-pos[None,:,:];d=np.linalg.norm(delta,axis=-1)
            neighbors=(d<neighbor)&(d>1e-9)
            near=np.maximum(neighbors.sum(axis=1),1)[:,None]
            alignment=(neighbors.astype(float)@vel)/near-vel
            cohesion=-np.sum(delta*neighbors[...,None],axis=1)/near
            weight=np.maximum(1-d/neighbor,0)*neighbors
            repel=np.sum(delta/np.maximum(d[...,None],1e-9)*weight[...,None],axis=1)
            desired+=.30*alignment+.25*cohesion+self.speed*repel
            if len(obs):
                diff=pos[:,None,:]-obs;dist=np.linalg.norm(diff,axis=-1)
                influence=np.maximum(1-(dist-limit)/neighbor,0)
                desired+=self.speed*np.sum(diff/np.maximum(dist[...,None],1e-9)*influence[...,None],axis=1)
            if self.kind!='flock':desired[:,1]=(target[:,1]-pos[:,1])/dt
            desired=cap(desired,self.speed)
            proposed=cap(vel+cap(desired-vel,acceleration*dt),self.speed)
            # Backtrack uniformly, then try independent moves in rotating order.
            # Conservative fallback can stall; record rather than hide stalls.
            candidate=pos+proposed*dt
            if not admissible(pos,candidate):
                limited+=1
                for factor in (.5,.25,.125,.0625):
                    candidate=pos+proposed*dt*factor
                    if admissible(pos,candidate):break
                else:
                    candidate=pos.copy()
                    for k in range(n):
                        j=(i+k)%n
                        attempt=candidate.copy();attempt[j]=pos[j]+proposed[j]*dt
                        if admissible(pos,attempt):candidate=attempt
            if not admissible(pos,candidate):raise RuntimeError('group swept clearance invariant failed')
            closest=min(closest,float(np.min(swept_distance(pos[ia]-pos[ib],candidate[ia]-candidate[ib]))))
            vel=(candidate-pos)/dt;distance+=float(np.linalg.norm(candidate-pos,axis=1).sum())
            pos=candidate;cache.append(pos.copy());vel_cache.append(vel.copy())
        self.positions=np.stack(cache);self.velocities=np.stack(vel_cache)
        self.travel=np.concatenate([np.zeros((1,n)),np.cumsum(np.linalg.norm(np.diff(self.positions,axis=0),axis=-1),axis=0)],axis=0)
        self.dt=dt;self.closest=closest;self.limited=limited;self.distance=distance;self.steps=steps
        self.headings=np.empty((steps+1,n),float)
        _,R=self.path.pose(0);last=np.full(n,math.atan2(R[0,2],R[2,2]))
        for i,v in enumerate(self.velocities):
            angle=np.arctan2(v[:,0],v[:,2])
            last=np.where(np.linalg.norm(v[:,[0,2]],axis=1)>1e-6,angle,last)
            self.headings[i]=last
        self.headings=np.unwrap(self.headings,axis=0)

    def member(self,index):
        if type(index) is not int or not 0<=index<self.count:raise ValueError('invalid actor member')
        return GroupMember(self,index)

    def report(self):
        return {'model':'bounded steering and swept-sphere centre clearance','members':self.count,
                'steps':self.steps,'limitedSteps':self.limited,'travelDistance':self.distance,
                'minimumPairDistance':self.closest,'playback':'artistic pingpong','physicalValidation':False}


class GroupMember:
    def __init__(self,group,index):
        self.group=group;self.index=index;self.wheel_radius=None

    def travel_distance(self,t):
        """Monotonic travelled distance even on artistic reverse playback."""
        if not math.isfinite(t):raise ValueError('invalid group time')
        g=self.group;period=math.floor(t/g.duration);p=t%g.duration
        f=min(p,g.duration-p)/g.dt;i=min(int(f),g.steps-1);a=np.clip(f-i,0,1)
        j=self.index;half=g.travel[-1,j]
        distance=(1-a)*g.travel[i,j]+a*g.travel[i+1,j]
        return float(2*half*period+(distance if p<=g.duration*.5 else 2*half-distance))

    def pose(self,t):
        if not math.isfinite(t):raise ValueError('invalid group time')
        g=self.group;p=t%g.duration;f=min(p,g.duration-p)/g.dt
        i=min(int(f),g.steps-1);a=np.clip(f-i,0,1)
        j=self.index
        pos=(1-a)*g.positions[i,j]+a*g.positions[i+1,j]
        angle=(1-a)*g.headings[i,j]+a*g.headings[i+1,j]
        c,s=math.cos(angle),math.sin(angle)
        # Keep orientation on reverse playback; no discontinuous 180 degree flip.
        return pos,np.array([[c,0,s],[0,1,0],[-s,0,c]])
