"""Finite-depth dispersive gravity waves on a periodic grid. Analytic linear
superposition, not breaking waves or a general fluid solver. Optional loop
quantizes modal frequencies to the nearest positive integer cycle count."""
import numpy as np

class WaveField:
    def __init__(self,width=12.,length=8.,depth=3.,count=24,seed=7,duration=30.,amplitude=.25,gravity=9.81):
        if not np.isfinite([width,length,depth,duration,amplitude,gravity]).all() or min(width,length,depth,duration,gravity)<=0 or amplitude<0 or not 1<=count<=256:raise ValueError('invalid waves')
        rng=np.random.default_rng(seed);self.duration=duration;self.width=width;self.length=length
        pairs=np.array([(i,j) for i in range(-5,6) for j in range(-5,6) if i or j]);pairs=pairs[rng.integers(len(pairs),size=count)]
        self.k=pairs*2*np.pi/np.array([width,length]);k=np.linalg.norm(self.k,axis=1);self.physical_omega=np.sqrt(gravity*k*np.tanh(k*depth));self.omega=np.maximum(1,np.round(self.physical_omega*duration/(2*np.pi)))*2*np.pi/duration
        a=rng.uniform(.5,1.5,count)/np.maximum(k,.5)**1.5;self.a=amplitude*a/a.sum();self.phase=rng.uniform(0,2*np.pi,count)
    def sample(self,x,z,t):
        x,z=np.broadcast_arrays(np.asarray(x,float),np.asarray(z,float));shape=x.shape;h=np.zeros(shape);dx=h.copy();dz=h.copy();velocity=h.copy();t=t%self.duration
        for (kx,kz),omega,a,phase in zip(self.k,self.omega,self.a,self.phase):
            q=kx*x+kz*z-omega*t+phase;s=np.sin(q);h+=a*np.cos(q);dx-=a*kx*s;dz-=a*kz*s;velocity+=a*omega*s
        normals=np.stack([-dx,np.ones(shape),-dz],axis=-1);normals/=np.linalg.norm(normals,axis=-1,keepdims=True)
        return h,normals,velocity
    def mesh(self,t,nx=48,nz=32):
        if not 2<=nx<=512 or not 2<=nz<=512:raise ValueError('invalid mesh resolution')
        x,z=np.meshgrid(np.linspace(0,self.width,nx),np.linspace(0,self.length,nz));h,n,_=self.sample(x,z,t);v=np.stack([x,h,z],axis=-1).reshape(-1,3);q=np.arange(nx*nz).reshape(nz,nx);a,b,c,d=q[:-1,:-1].ravel(),q[:-1,1:].ravel(),q[1:,:-1].ravel(),q[1:,1:].ravel();f=np.concatenate([np.stack([a,c,b],1),np.stack([b,c,d],1)]);return v,f,n.reshape(-1,3)
