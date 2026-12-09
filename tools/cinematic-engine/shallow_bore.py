"""Conservative 1D shallow-water bore solver on a periodic, flat, fully wet bed.
Rusanov finite volumes, adaptive CFL. Hydraulic shocks approximate bore-like
breaking; no overturning, spray particles, wet/dry, or 3D Navier-Stokes.
Playback is explicitly forward or pingpong (the latter reverses simulation time).
"""
import numpy as np

def flux(q,g):
    h,m=q[...,0],q[...,1]
    return np.stack([m,m*m/h+.5*g*h*h],axis=-1)

def advance(q,dx,dt,g=9.81):
    q=np.asarray(q,float)
    if q.ndim!=2 or q.shape[1]!=2 or not 16<=len(q)<=512 or not np.isfinite(q).all() or np.any(q[:,0]<=0) or not np.isfinite([dx,dt,g]).all() or min(dx,dt,g)<=0:raise ValueError("invalid fully wet state")
    speed=np.abs(q[:,1]/q[:,0])+np.sqrt(g*q[:,0])
    if dt*speed.max()/dx>.45+1e-12:raise ValueError("CFL exceeded")
    right=np.roll(q,-1,axis=0);a=np.maximum(speed,np.roll(speed,-1))
    f=.5*(flux(q,g)+flux(right,g))-.5*a[:,None]*(right-q)
    nxt=q-dt/dx*(f-np.roll(f,1,axis=0))
    if not np.isfinite(nxt).all() or np.any(nxt[:,0]<=1e-8):raise RuntimeError("invalid water state")
    return nxt

def energy(q,dx,g=9.81):
    return float(np.sum(.5*q[:,1]**2/q[:,0]+.5*g*q[:,0]**2)*dx)

def star_state(left,right,g=9.81):
    """Exact fully wet, initially stationary dam-break intermediate state."""
    if not np.isfinite([left,right,g]).all() or not left>right>0 or g<=0:raise ValueError("invalid dam break")
    def eq(h):return 2*(np.sqrt(g*h)-np.sqrt(g*left))+(h-right)*np.sqrt(.5*g*(1/h+1/right))
    lo,hi=right,left
    for _ in range(70):
        mid=(lo+hi)/2
        if eq(mid)>0:hi=mid
        else:lo=mid
    h=(lo+hi)/2;u=2*(np.sqrt(g*left)-np.sqrt(g*h))
    return h,u,h*u/(h-right)

class BoreField:
    def __init__(self,width=12.,length=8.,duration=4.,cells=256,frames=96,left_depth=1.,right_depth=.25,gravity=9.81,playback="pingpong",foam_gain=1.):
        if type(cells) is not int or type(frames) is not int or not 32<=cells<=512 or not 8<=frames<=240 or cells*frames>100000:raise ValueError("invalid bore cache budget")
        if not np.isfinite([width,length,duration,left_depth,right_depth,gravity,foam_gain]).all() or not 1<=width<=100 or not 1<=length<=100 or not .1<=duration<=30 or not .01<=right_depth<left_depth<=5 or not 1<=gravity<=20 or not 0<=foam_gain<=10 or playback not in ("forward","pingpong"):raise ValueError("invalid bore options")
        self.width=width;self.length=length;self.duration=duration;self.playback=playback;self.dx=width/cells;self.g=gravity;self.foam_gain=foam_gain
        self.rest=(left_depth+right_depth)/2
        q=np.zeros((cells,2));q[:,0]=np.where(np.arange(cells)<cells//2,left_depth,right_depth)
        self.rest=float(q[:,0].mean());self.initial_mass=float(q[:,0].sum()*self.dx);self.initial_energy=energy(q,self.dx,gravity)
        self.times=np.linspace(0,duration/(2 if playback=="pingpong" else 1),frames)
        states=[q.copy()];now=0.;steps=0
        for target in self.times[1:]:
            while now<target-1e-12:
                speed=np.max(np.abs(q[:,1]/q[:,0])+np.sqrt(gravity*q[:,0]))
                dt=min(target-now,.4*self.dx/speed);q=advance(q,self.dx,dt,gravity);now+=dt;steps+=1
                if steps>20000:raise ValueError("bore integration step budget exceeded")
            states.append(q.copy())
        self.cache=np.stack(states);self.steps=steps
        self.mass_error=float(np.max(np.abs(self.cache[:,:,0].sum(1)*self.dx-self.initial_mass)))
        self.final_energy=energy(q,self.dx,gravity)
        if self.mass_error>1e-9*max(self.initial_mass,1) or self.final_energy>self.initial_energy*(1+1e-9):raise RuntimeError("conservation audit failed")
    def _time(self,t):
        if not np.isfinite(t):raise ValueError("invalid time")
        if self.playback=="forward":return np.clip(t,0,self.duration),1. if 0<t<self.duration else 0.
        p=t%self.duration
        return (p,1.) if p<self.duration/2 else (self.duration-p,-1.)
    def _state(self,t):
        t,sign=self._time(t);p=t/self.times[-1]*(len(self.times)-1);i=min(int(p),len(self.times)-2);a=p-i
        q=self.cache[i]*(1-a)+self.cache[i+1]*a
        dq=(self.cache[i+1]-self.cache[i])/(self.times[i+1]-self.times[i])*sign
        return q,dq
    def _interp(self,arr,x):
        p=np.asarray(x,float)/self.dx-.5;i=np.floor(p).astype(int);a=p-i
        return arr[i%len(arr)]*(1-a)+arr[(i+1)%len(arr)]*a
    def sample(self,x,z,t):
        x,z=np.broadcast_arrays(np.asarray(x,float),np.asarray(z,float))
        if not np.isfinite(x).all() or not np.isfinite(z).all():raise ValueError("invalid water coordinates")
        q,dq=self._state(t);h=self._interp(q[:,0],x)-self.rest
        i=np.floor(x/self.dx-.5).astype(int);slope=(q[(i+1)%len(q),0]-q[i%len(q),0])/self.dx
        n=np.stack([-slope,np.ones_like(h),np.zeros_like(h)],axis=-1);n/=np.linalg.norm(n,axis=-1,keepdims=True)
        return h,n,self._interp(dq[:,0],x)
    def wake(self,x,z,t):
        # Artistic foam indicator of compressive fronts, not aeration CFD.
        x,z=np.broadcast_arrays(np.asarray(x,float),np.asarray(z,float));q,_=self._state(t)
        u=q[:,1]/q[:,0];compression=np.maximum((np.roll(u,1)-np.roll(u,-1))/(2*self.dx),0)
        foam=np.clip(self._interp(compression,x)*self.foam_gain,0,1)
        return self.sample(x,z,t)[0],foam
    def mesh(self,t,nx=48,nz=32):
        from waves import WaveField
        return WaveField.mesh(self,t,nx,nz)
    def report(self):
        return {"solver":"1D periodic fully-wet shallow-water Rusanov","steps":self.steps,"massAbsoluteError":self.mass_error,"initialEnergy":self.initial_energy,"finalEnergy":self.final_energy,"playback":self.playback,"physicalValidation":False,"overturning":False}
