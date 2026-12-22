"""Bounded 2-D shallow-water solver, periodic bed and optional wet/dry shoreline.
Hydraulic shocks approximate breaking bores; no overturning or spray.
"""
import numpy as np


def flux(q, axis, g):
    h, mx, mz = np.moveaxis(q, -1, 0)
    m = mx if axis == 1 else mz
    f = q * (m / h)[..., None]
    f[..., 1 if axis == 1 else 2] += .5*g*h*h
    return f


def speeds(q, g):
    h = q[..., 0]
    c = np.sqrt(g*h)
    return np.abs(q[..., 1]/h)+c, np.abs(q[..., 2]/h)+c


def advance(q, dx, dz, dt, g=9.81):
    q = np.asarray(q, dtype=float)
    if (q.ndim != 3 or q.shape[-1] != 3 or not 8 <= min(q.shape[:2]) <= max(q.shape[:2]) <= 256
        or not np.isfinite(q).all() or np.any(q[..., 0] <= 0)
        or not np.isfinite([dx,dz,dt,g]).all() or min(dx,dz,dt,g) <= 0):
        raise ValueError('invalid fully wet 2D state')
    sx, sz = speeds(q,g)
    if dt*(sx.max()/dx+sz.max()/dz) > .4+1e-12:
        raise ValueError('2D CFL exceeded')
    out = q.copy()
    for axis, spacing, speed in ((1,dx,sx),(0,dz,sz)):
        r = np.roll(q,-1,axis=axis)
        f = .5*(flux(q,axis,g)+flux(r,axis,g)-np.maximum(speed,np.roll(speed,-1,axis=axis))[...,None]*(r-q))
        out -= dt/spacing*(f-np.roll(f,1,axis=axis))
    if not np.isfinite(out).all() or np.any(out[...,0] <= 1e-8):
        raise RuntimeError('invalid 2D water state')
    return out


def energy(q, dx, dz, g):
    h = q[...,0]
    return float(np.sum(.5*np.sum(q[...,1:]**2,axis=-1)/h+.5*g*h*h)*dx*dz)


class Bore2D:
    def __init__(self,width=12.,length=8.,duration=4.,cells_x=96,cells_z=64,frames=48,
                 left_depth=1.,right_depth=.25,gravity=9.81,playback='pingpong',foam_gain=1.,initial='radial',bed_height=0.,shoreline=False,shoreline_flux='rusanov'):
        if (any(type(v) is not int for v in (cells_x,cells_z,frames)) or
            not 16<=cells_x<=256 or not 16<=cells_z<=256 or not 8<=frames<=240 or cells_x*cells_z*frames>1000000):
            raise ValueError('invalid 2D cache budget')
        if type(shoreline) is not bool:raise ValueError('invalid shoreline option')
        if shoreline_flux not in ('rusanov','hll') or (shoreline_flux!='rusanov' and not shoreline):raise ValueError('invalid shoreline flux option')
        if (not np.isfinite([width,length,duration,left_depth,right_depth,gravity,foam_gain,bed_height]).all() or
            not 1<=width<=100 or not 1<=length<=100 or not .1<=duration<=30 or
            not .01<=right_depth<left_depth<=5 or not 1<=gravity<=20 or not 0<=foam_gain<=10 or
            not 0<=bed_height<=(left_depth if shoreline else right_depth*.5) or playback not in ('forward','pingpong') or initial not in ('radial','planar')):
            raise ValueError('invalid 2D options')
        self.width,self.length,self.duration,self.playback = width,length,duration,playback
        self.dx,self.dz,self.g,self.foam_gain = width/cells_x,length/cells_z,gravity,foam_gain
        x,z=np.meshgrid((np.arange(cells_x)+.5)*self.dx,(np.arange(cells_z)+.5)*self.dz)
        high = ((x-width/2)**2+(z-length/2)**2 < (.23*min(width,length))**2) if initial=='radial' else x<width/2
        q=np.zeros((cells_z,cells_x,3));q[...,0]=np.where(high,left_depth,right_depth)
        self.rest=float(q[...,0].mean());self.bed_height=bed_height
        self.bed=bed_height*.5*(1+np.cos(2*np.pi*x/width)*np.cos(2*np.pi*z/length))
        self.shoreline=shoreline;self.shoreline_flux=shoreline_flux
        q[...,0]-=self.bed
        if shoreline:q[...,0]=np.maximum(q[...,0],0)
        initial_total=q.sum(axis=(0,1))*self.dx*self.dz
        get_speeds=speeds
        if shoreline:
            from shoreline import advance_shoreline,wet_energy,wet_speeds
            step=lambda q,dt:advance_shoreline(q,self.bed,self.dx,self.dz,dt,gravity,flux_scheme=shoreline_flux)
            measure=lambda q:wet_energy(q,self.bed,self.dx,self.dz,gravity)
            get_speeds=wet_speeds
        elif bed_height:
            from hydro_bed import advance_bed,bed_energy
            step=lambda q,dt:advance_bed(q,self.bed,self.dx,self.dz,dt,gravity)
            measure=lambda q:bed_energy(q,self.bed,self.dx,self.dz,gravity)
        else:
            step=lambda q,dt:advance(q,self.dx,self.dz,dt,gravity)
            measure=lambda q:energy(q,self.dx,self.dz,gravity)
        self.initial_energy=measure(q)
        self.times=np.linspace(0,duration/(2 if playback=='pingpong' else 1),frames)
        states=[q.copy()];now=0.;steps=0;max_error=0.;last_energy=self.initial_energy
        for target in self.times[1:]:
            while now<target-1e-12:
                sx,sz=get_speeds(q,gravity);rate=sx.max()/self.dx+sz.max()/self.dz;dt=min(target-now,(.19 if shoreline_flux=='hll' else .35)/rate) if rate else target-now
                q=step(q,dt);now+=dt;steps+=1
                if steps>8000:raise ValueError('2D integration step budget exceeded')
            total=q.sum(axis=(0,1))*self.dx*self.dz
            error=abs(total[0]-initial_total[0]) if bed_height or shoreline else np.max(np.abs(total-initial_total))
            max_error=max(max_error,float(error))
            e=measure(q)
            if e>last_energy+1e-9*max(self.initial_energy,1):raise RuntimeError('2D energy audit failed')
            last_energy=e;states.append(q.copy())
        if max_error>1e-9*max(float(initial_total[0]),1):raise RuntimeError('2D conservation audit failed')
        self.cache=np.stack(states);self.steps=steps;self.conservation_error=max_error;self.final_energy=last_energy

    def _state(self,t):
        if not np.isfinite(t):raise ValueError('invalid time')
        if self.playback=='pingpong':
            p=t%self.duration;time,sign=(p,1.) if p<self.duration/2 else (self.duration-p,-1.)
        else:time,sign=np.clip(t,0,self.duration),1. if 0<t<self.duration else 0.
        p=time/self.times[-1]*(len(self.times)-1);i=min(int(p),len(self.times)-2);a=p-i
        return self.cache[i]*(1-a)+self.cache[i+1]*a,(self.cache[i+1]-self.cache[i])/(self.times[i+1]-self.times[i])*sign

    def _coords(self,x,z):
        x,z=np.broadcast_arrays(np.asarray(x,float),np.asarray(z,float))
        if not np.isfinite(x).all() or not np.isfinite(z).all():raise ValueError('invalid coordinates')
        px=(x%self.width)/self.dx-.5;pz=(z%self.length)/self.dz-.5
        ix=np.floor(px).astype(int);iz=np.floor(pz).astype(int)
        return ix,iz,px-ix,pz-iz

    def _corners(self,a,c):
        ix,iz,_,_=c;nz,nx=a.shape
        return a[iz%nz,ix%nx],a[iz%nz,(ix+1)%nx],a[(iz+1)%nz,ix%nx],a[(iz+1)%nz,(ix+1)%nx]

    def _interp(self,a,c):
        _,_,u,v=c;a,b,d,e=self._corners(a,c)
        return (a*(1-u)+b*u)*(1-v)+(d*(1-u)+e*u)*v

    def sample(self,x,z,t):
        c=self._coords(x,z);q,dq=self._state(t);h=q[...,0]+self.bed;_,_,u,v=c;a,b,d,e=self._corners(h,c)
        sx=((b-a)*(1-v)+(e-d)*v)/self.dx;sz=((d-a)*(1-u)+(e-b)*u)/self.dz
        height=self._interp(h,c)-self.rest;n=np.stack([-sx,np.ones_like(height),-sz],-1);n/=np.linalg.norm(n,axis=-1,keepdims=True)
        return height,n,self._interp(dq[...,0],c)

    def water_depth(self,x,z,t):
        """Interpolated depth above bed, not absolute free surface elevation."""
        q,_=self._state(t)
        return self._interp(q[...,0],self._coords(x,z))

    def flow_velocity(self,x,z,t):
        """Depth-averaged X/Z velocity from the actual cached conservative state."""
        c=self._coords(x,z);q,_=self._state(t)
        if self.shoreline:
            from shoreline import velocities
            uv=velocities(q)
        else:uv=q[...,1:]/q[...,0,None]
        # Reverse horizontal flow on artistic reverse playback.
        if self.playback=='pingpong' and t%self.duration>self.duration*.5:uv=-uv
        return np.stack([self._interp(uv[...,0],c),self._interp(uv[...,1],c)],axis=-1)

    def wake(self,x,z,t):
        c=self._coords(x,z);q,_=self._state(t)
        if self.shoreline:
            from shoreline import velocities
            uv=velocities(q);u,v=uv[...,0],uv[...,1]
        else:u=q[...,1]/q[...,0];v=q[...,2]/q[...,0]
        div=(np.roll(u,-1,1)-np.roll(u,1,1))/(2*self.dx)+(np.roll(v,-1,0)-np.roll(v,1,0))/(2*self.dz)
        foam=np.clip(self._interp(np.maximum(-div,0),c)*self.foam_gain,0,1)
        if self.shoreline:foam=np.where(self._interp(q[...,0],c)>1e-6,foam,0.)
        return self._interp(q[...,0]+self.bed,c)-self.rest,foam

    def mesh(self,t,nx=48,nz=32):
        from waves import WaveField
        vertices,faces,normals=WaveField.mesh(self,t,nx,nz)
        if self.shoreline:
            q,_=self._state(t);wet=self._interp(q[...,0],self._coords(vertices[:,0],vertices[:,2]))>1e-6
            faces=faces[np.all(wet[faces],axis=1)]
        return vertices,faces,normals

    def report(self):
        return {'solver':('2D periodic wet/dry hydrostatic '+('HLL' if self.shoreline_flux=='hll' else 'Rusanov')) if self.shoreline else '2D periodic fully-wet Rusanov','steps':self.steps,'conservationError':self.conservation_error,
                'initialEnergy':self.initial_energy,'finalEnergy':self.final_energy,'playback':self.playback,
                'bedHeight':self.bed_height,'shoreline':self.shoreline,'shorelineFlux':self.shoreline_flux,'conservationScope':'mass only over variable bed or wet/dry' if self.bed_height or self.shoreline else 'mass and momentum','physicalValidation':False,'overturning':False}
