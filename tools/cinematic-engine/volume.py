"""Small periodic 3D smoke grid with spectral pressure projection and
semi-Lagrangian trilinear advection. No solid walls or combustion chemistry.
Camera-facing Beer-Lambert projection is a compositing layer, not ray tracing.
"""
import numpy as np
from scipy.ndimage import map_coordinates

class Fluid3D:
    def __init__(self,shape=(16,24,24),dt=.16):
        if len(shape)!=3 or min(shape)<8 or np.prod(shape)>262144 or not 0<dt<=.5:raise ValueError('invalid grid')
        self.shape=tuple(shape);self.dt=dt;self.coords=np.indices(shape,dtype=np.float32);self.u=np.zeros((3,*shape),np.float32);self.rho=np.zeros(shape,np.float32)
        k=[]
        for axis,n in enumerate(shape):
            a=2*np.pi*np.fft.fftfreq(n)
            if n%2==0:a[n//2]=0
            k.append(a.reshape(tuple(n if i==axis else 1 for i in range(3))))
        self.k=k;self.k2=sum(a*a for a in k)
    def project(self,u):
        U=[np.fft.fftn(q) for q in u];dot=sum(k*q for k,q in zip(self.k,U));factor=np.divide(dot,self.k2,out=np.zeros_like(dot),where=self.k2>0)
        return np.stack([np.fft.ifftn(q-k*factor).real for k,q in zip(self.k,U)]).astype(np.float32)
    def divergence(self,u=None):
        return np.fft.ifftn(1j*sum(k*np.fft.fftn(q) for k,q in zip(self.k,self.u if u is None else u))).real
    def step(self,source,buoyancy=.8):
        source=np.asarray(source,np.float32)
        if source.shape!=self.shape or not np.isfinite(source).all() or np.any(source<0):raise ValueError('invalid source')
        self.rho+=source*self.dt;self.u[1]-=self.dt*buoyancy*self.rho
        coords=self.coords-self.u*self.dt
        adv=lambda q:map_coordinates(q,coords,order=1,mode='grid-wrap',prefilter=False)
        diff=lambda q,k:np.fft.ifftn(np.fft.fftn(q)*np.exp(-self.dt*k*self.k2)).real
        self.u=self.project(np.stack([diff(adv(q),.08) for q in self.u]));self.rho=np.maximum(diff(adv(self.rho),.04)*.985,0).astype(np.float32)
        if not np.isfinite(self.rho).all() or not np.isfinite(self.u).all():raise RuntimeError('unstable volume')
        return self.rho.copy()

def opacity(density,extinction=1.):
    if extinction<0 or not np.isfinite(extinction):raise ValueError('invalid extinction')
    return -np.expm1(-extinction*np.maximum(density,0).mean(axis=0))

class VolumeLoop:
    def __init__(self,shape=(16,24,24),frames=48,seed=1):
        if not 16<=frames<=240 or np.prod(shape)*frames>12_000_000:raise ValueError('volume cache budget')
        f=Fluid3D(shape);z,y,x=f.coords;nz,ny,nx=shape;rng=np.random.default_rng(seed);cx=nx*(.5+rng.uniform(-.05,.05));source=np.exp(-((x-cx)/(nx*.11))**2-((y-ny*.75)/(ny*.09))**2-((z-nz*.5)/(nz*.15))**2).astype(np.float32)
        overlap=frames//4;clip=[]
        for i in range(frames+overlap+frames//2):
            q=f.step(source)
            if i>=frames//2:clip.append(q)
        self.cache=np.stack(clip[:frames]);a=np.linspace(0,1,overlap,dtype=np.float32);a=(a*a*(3-2*a))[:,None,None,None];self.cache[:overlap]=np.stack(clip[frames:])*(1-a)+self.cache[:overlap]*a
    def sample(self,t,duration):
        if duration<=0:raise ValueError('invalid duration')
        p=t/duration%1*len(self.cache);i=int(p);a=p-i;return self.cache[i]*(1-a)+self.cache[(i+1)%len(self.cache)]*a

def lit_projection(density,extinction=4.,shadow=2.,emission=0.):
    """Front-to-back volume integration with directional self attenuation.
    Emission is a density-driven artistic fire proxy, not combustion."""
    q=np.asarray(density,float)
    if q.ndim!=3 or not np.isfinite(q).all() or np.any(q<0) or not np.isfinite([extinction,shadow,emission]).all() or min(extinction,shadow,emission)<0:raise ValueError('invalid volume projection')
    # light from above (-Y), view along +Z
    light=np.exp(-shadow*(np.cumsum(q,axis=1)-.5*q)/q.shape[1]);a=-np.expm1(-extinction*q/q.shape[0]);trans=np.concatenate([np.ones_like(a[:1]),np.cumprod(1-a[:-1],axis=0)],axis=0);weights=a*trans
    alpha=weights.sum(axis=0);shade=(weights*(.22+.78*light)).sum(axis=0);glow=(weights*np.minimum(q*emission,1)).sum(axis=0)
    return np.clip(alpha,0,1),shade,glow
