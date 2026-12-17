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

class GerstnerField(WaveField):
    """Loopable 3D parametric surface on the existing finite-depth spectrum.

    Horizontal particle excursion sharpens crests without overturning.
    This is not a breaking-wave or pressure/volume solver. Coordinates
    are Lagrangian surface labels, not Eulerian world positions.
    """
    def __init__(self, *, steepness=.65, **kwargs):
        if type(steepness) not in (int,float) or not np.isfinite(steepness) or not 0<=steepness<=.85:
            raise ValueError('invalid Gerstner steepness')
        super().__init__(**kwargs)
        k=np.linalg.norm(self.k,axis=1)
        if not np.isfinite(k).all() or np.any(k<=0):
            raise ValueError('invalid Gerstner wave vectors')
        self.direction=self.k/k[:,None]
        # Bound the spectral norm of the horizontal Jacobian perturbation.
        # Its smallest eigenvalue is at least 1-steepness everywhere.
        weighted=float(np.dot(self.a,k))
        if not np.isfinite(weighted):raise ValueError('invalid Gerstner slope budget')
        self.chop=min(1.,steepness/weighted) if weighted>0 else 0.

    def surface(self,x,z,t):
        x,z=np.broadcast_arrays(np.asarray(x,float),np.asarray(z,float))
        if not np.isfinite(t) or not np.isfinite(x).all() or not np.isfinite(z).all() or x.size>512**2:
            raise ValueError('invalid Gerstner sample')
        t=t%self.duration
        pos=np.stack([x,np.zeros_like(x),z],axis=-1)
        tx=np.zeros_like(pos);tx[...,0]=1
        tz=np.zeros_like(pos);tz[...,2]=1
        velocity=np.zeros_like(pos)
        for (kx,kz),(ux,uz),omega,a,phase in zip(self.k,self.direction,self.omega,self.a,self.phase):
            q=kx*x+kz*z-omega*t+phase;s=np.sin(q);c=np.cos(q)
            horizontal=self.chop*a*np.array([ux,0.,uz])
            vertical=np.array([0.,a,0.])
            pos+=-s[...,None]*horizontal+c[...,None]*vertical
            derivative=-c[...,None]*horizontal-s[...,None]*vertical
            tx+=kx*derivative;tz+=kz*derivative
            velocity-=omega*derivative
        normals=np.cross(tz,tx)
        magnitude=np.linalg.norm(normals,axis=-1,keepdims=True)
        if np.any(magnitude<=1e-12) or not all(np.isfinite(v).all() for v in (pos,normals,velocity)):
            raise ValueError('invalid Gerstner geometry')
        return pos,normals/magnitude,velocity

    def foam_at_labels(self,x,z,t):
        """Instantaneous crest-compression visual proxy in surface-label space.

        No breaking waves, bubbles, foam transport or conserved foam mass.
        The same spectrum and horizontal Jacobian as surface() are used.
        """
        x,z=np.broadcast_arrays(np.asarray(x,float),np.asarray(z,float))
        if not np.isfinite(t) or not np.isfinite(x).all() or not np.isfinite(z).all() or x.size>512**2:
            raise ValueError('invalid Gerstner foam sample')
        t=t%self.duration
        jxx=np.ones_like(x);jzz=np.ones_like(x);jxz=np.zeros_like(x);height=np.zeros_like(x)
        for (kx,kz),(ux,uz),omega,a,phase in zip(self.k,self.direction,self.omega,self.a,self.phase):
            c=np.cos(kx*x+kz*z-omega*t+phase)
            jxx-=self.chop*a*kx*ux*c
            jzz-=self.chop*a*kz*uz*c
            jxz-=self.chop*a*kz*ux*c
            height+=a*c
        compression=np.clip(1-(jxx*jzz-jxz*jxz),0,1)
        total=float(self.a.sum())
        if total<=0:return np.zeros_like(height)
        crest=np.clip((height/total-.12)/.65,0,1)
        strength=np.clip((compression-.12)/.48,0,1)
        return crest*strength*strength*(3-2*strength)

    def sample(self,x,z,t):
        # Same labels as surface(); callers requiring Eulerian water queries
        # must retain the existing dispersive or nonlinear-water models.
        pos,n,velocity=self.surface(x,z,t)
        return pos[...,1],n,velocity[...,1]

    def mesh(self,t,nx=48,nz=32):
        if type(nx) is not int or type(nz) is not int or not 2<=nx<=512 or not 2<=nz<=512:
            raise ValueError('invalid mesh resolution')
        x,z=np.meshgrid(np.linspace(0,self.width,nx),np.linspace(0,self.length,nz))
        v,n,_=self.surface(x,z,t)
        q=np.arange(nx*nz).reshape(nz,nx)
        a,b,c,d=q[:-1,:-1].ravel(),q[:-1,1:].ravel(),q[1:,:-1].ravel(),q[1:,1:].ravel()
        faces=np.concatenate([np.stack([a,c,b],1),np.stack([b,c,d],1)])
        return v.reshape(-1,3),faces,n.reshape(-1,3)
