"""Periodic 2D incompressible smoke prototype. Semi-Lagrangian transport,
FFT pressure projection, viscosity and scalar diffusion. Not 3D CFD.
"""
import numpy as np
import cv2 as cv

class Fluid2D:
    def __init__(self,w,h,dt=.15,viscosity=.08,diffusion=.04,decay=.985):
        if min(w,h)<8 or not 0<dt<=1 or min(viscosity,diffusion)<0 or not 0<decay<=1:raise ValueError('invalid fluid parameters')
        self.w,self.h,self.dt,self.nu,self.diff,self.decay=w,h,dt,viscosity,diffusion,decay
        self.y,self.x=np.mgrid[:h,:w].astype(np.float32)
        self.kx=2*np.pi*np.fft.fftfreq(w)[None,:];self.ky=2*np.pi*np.fft.fftfreq(h)[:,None]
        # Nyquist derivative modes are zero for real-valued even grids.
        if w%2==0:self.kx[0,w//2]=0
        if h%2==0:self.ky[h//2,0]=0
        self.k2=self.kx**2+self.ky**2
        self.u=np.zeros((h,w,2),np.float32);self.density=np.zeros((h,w),np.float32)
    def project(self,u):
        U,V=(np.fft.fft2(u[:,:,i]) for i in range(2));dot=self.kx*U+self.ky*V
        factor=np.divide(dot,self.k2,out=np.zeros_like(dot),where=self.k2>0)
        return np.stack([np.fft.ifft2(U-self.kx*factor).real,np.fft.ifft2(V-self.ky*factor).real],axis=-1).astype(np.float32)
    def divergence(self,u=None):
        u=self.u if u is None else u
        return np.fft.ifft2(1j*(self.kx*np.fft.fft2(u[:,:,0])+self.ky*np.fft.fft2(u[:,:,1]))).real
    def advect(self,q):
        return cv.remap(q,self.x-self.dt*self.u[:,:,0],self.y-self.dt*self.u[:,:,1],cv.INTER_LINEAR,borderMode=cv.BORDER_WRAP)
    def diffuse(self,q,k):
        return np.fft.ifft2(np.fft.fft2(q)*np.exp(-k*self.dt*self.k2)).real.astype(np.float32)
    def step(self,source=None,force=None,buoyancy=.8):
        if source is not None:
            source=np.asarray(source,np.float32)
            if source.shape!=self.density.shape or not np.isfinite(source).all() or np.any(source<0):raise ValueError('invalid smoke source')
            self.density+=self.dt*source
        if force is not None:
            force=np.asarray(force,np.float32)
            if force.shape!=self.u.shape or not np.isfinite(force).all():raise ValueError('invalid force')
            self.u+=self.dt*force
        self.u[:,:,1]-=self.dt*buoyancy*self.density
        v=self.advect(self.u);self.u=self.project(np.stack([self.diffuse(v[:,:,i],self.nu) for i in range(2)],axis=-1))
        self.density=np.maximum(self.diffuse(self.advect(self.density),self.diff)*self.decay,0)
        if not np.isfinite(self.u).all() or not np.isfinite(self.density).all():raise RuntimeError('fluid diverged')
        return self.density.copy()

class SmokeLoop:
    """Precomputed deterministic density clip. Short overlap blends two physical
    simulation times to obtain periodic output; blend itself is not a CFD state.
    """
    def __init__(self,w=96,h=64,frames=96,seed=1):
        if not 16<=frames<=600 or w*h*frames>16_000_000:raise ValueError('fluid cache budget')
        f=Fluid2D(w,h);rng=np.random.default_rng(seed);cx=w*.5+rng.uniform(-w*.03,w*.03)
        source=np.exp(-((f.x-cx)/(w*.075))**2-((f.y-h*.82)/(h*.055))**2).astype(np.float32)*.65
        force=np.zeros_like(f.u);force[:,:,0]=.08*np.sin(f.y/h*2*np.pi)
        overlap=max(4,frames//4);clip=[]
        for i in range(frames+overlap+frames//2):
            d=f.step(source,force)
            if i>=frames//2:clip.append(d)
        self.cache=np.stack(clip[:frames]);tail=np.stack(clip[frames:frames+overlap]);a=np.linspace(0,1,overlap,dtype=np.float32);a=(a*a*(3-2*a))[:,None,None]
        self.cache[:overlap]=tail*(1-a)+self.cache[:overlap]*a
        self.cache/=max(float(self.cache.max()),1e-8)
    def sample(self,t,duration):
        if duration<=0:raise ValueError('invalid duration')
        p=t/duration%1*len(self.cache);i=int(p);a=p-i
        return self.cache[i]*(1-a)+self.cache[(i+1)%len(self.cache)]*a
