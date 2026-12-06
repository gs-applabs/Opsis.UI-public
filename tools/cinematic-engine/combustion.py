"""Bounded reaction/advection fire model. Dimensionless reduced chemistry, not engineering CFD."""
import numpy as np
from scipy.ndimage import map_coordinates
from volume import Fluid3D

class Combustion(Fluid3D):
    def __init__(self,shape=(16,24,24),dt=.12):
        super().__init__(shape,dt)
        self.fuel=np.zeros(shape,np.float32)
        self.heat=np.zeros(shape,np.float32)
    def react(self,source,ignition):
        # Fuel-limited one-step reaction, heat release, soot production, cooling.
        self.fuel=np.minimum(self.fuel+source*self.dt,4.)
        self.heat=np.minimum(self.heat+ignition*self.dt,6.)
        rate=2.5*np.clip((self.heat-.3)/.7,0,1)
        burned=self.fuel*(-np.expm1(-rate*self.dt))
        self.fuel-=burned
        self.heat=np.minimum(self.heat+3*burned,6.)
        self.rho=np.minimum(self.rho+.45*burned,4.)
        return burned
    def step(self,source,ignition=None):
        source=np.asarray(source,np.float32)
        ignition=source*2 if ignition is None else np.asarray(ignition,np.float32)
        for q in (source,ignition):
            if q.shape!=self.shape or not np.isfinite(q).all() or np.any(q<0) or np.any(q>10):raise ValueError('invalid combustion source')
        self.react(source,ignition)
        self.u[1]-=self.dt*(.9*self.heat-.08*self.rho)
        # Existing periodic spectral projection; semi-Lagrangian scalar transport.
        coords=self.coords-self.u*self.dt
        adv=lambda q:map_coordinates(q,coords,order=1,mode='grid-wrap',prefilter=False)
        diff=lambda q,k:np.fft.ifftn(np.fft.fftn(q)*np.exp(-self.dt*k*self.k2)).real
        self.u=self.project(np.stack([diff(adv(q),.09) for q in self.u]))
        self.fuel=np.clip(adv(self.fuel),0,4).astype(np.float32)
        self.heat=np.clip(diff(adv(self.heat),.05)*np.exp(-.65*self.dt),0,6).astype(np.float32)
        self.rho=np.clip(diff(adv(self.rho),.04)*np.exp(-.22*self.dt),0,4).astype(np.float32)
        if not all(np.isfinite(q).all() for q in (self.u,self.fuel,self.heat,self.rho)):raise RuntimeError('unstable combustion')
        return np.stack([self.rho,self.heat])

class FireLoop:
    def __init__(self,shape=(16,24,24),frames=48,seed=1):
        if type(frames) is not int or not 16<=frames<=120 or np.prod(shape)*frames*2>8_000_000:raise ValueError('fire cache budget')
        f=Combustion(shape);z,y,x=f.coords;nz,ny,nx=shape
        rng=np.random.default_rng(seed);cx=nx*(.5+rng.uniform(-.05,.05))
        source=np.exp(-((x-cx)/(nx*.12))**2-((y-ny*.76)/(ny*.09))**2-((z-nz*.5)/(nz*.16))**2).astype(np.float32)*2
        overlap=frames//4;warm=frames//2;clip=[]
        for i in range(warm+frames+overlap):
            q=f.step(source*(.8+.2*np.sin(i*.27)))
            if i>=warm:clip.append(q)
        self.cache=np.stack(clip[:frames])
        a=np.linspace(0,1,overlap,dtype=np.float32);a=(a*a*(3-2*a))[:,None,None,None,None]
        self.cache[:overlap]=np.stack(clip[frames:])*(1-a)+self.cache[:overlap]*a
    def sample(self,t,duration):
        if not np.isfinite([t,duration]).all() or duration<=0:raise ValueError('invalid fire time')
        p=t/duration%1*len(self.cache);i=int(p);a=p-i
        return self.cache[i]*(1-a)+self.cache[(i+1)%len(self.cache)]*a

def project_fire(state,extinction=4.):
    # Front-to-back transport. Emission depends on heat, not smoke density.
    state=np.asarray(state,float)
    if state.ndim!=4 or state.shape[0]!=2 or not np.isfinite(state).all() or np.any(state<0) or not np.isfinite(extinction) or extinction<0:raise ValueError('invalid fire projection')
    rho,heat=state;dz=1/rho.shape[0];tau=extinction*rho*dz
    trans=np.exp(-(np.cumsum(tau,axis=0)-tau))
    alpha=-np.expm1(-tau.sum(axis=0))
    hot=np.clip((heat-.25)/2,0,1)
    # Artistic temperature palette, not calibrated blackbody radiance.
    rgb=np.stack([hot,hot**1.7*.65,hot**3*.25],axis=-1)
    emission=(trans[...,None]*rgb*dz*3).sum(axis=0)
    return alpha,np.clip(emission,0,1)
