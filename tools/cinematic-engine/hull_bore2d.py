"""Nonlinear depth-averaged water/hull horizontal momentum exchange.

Reuses the existing flat-bed Rusanov finite-volume step and Bore2D surface
interpolation. Fully wet, periodic water grid; bounded free hull translation.
Vertical position is hydrostatic, pitch/roll follow surface normal. Pingpong
is explicitly artistic reverse playback, not physically periodic CFD.
"""
import numpy as np
from bore2d import Bore2D, advance, speeds, energy


def _scalar(value, lo, hi, name):
    if type(value) not in (int,float) or not np.isfinite(value) or not lo<=value<=hi:
        raise ValueError('invalid '+name)
    return float(value)


def _vec(value, name):
    v=np.asarray(value,dtype=float)
    if v.shape!=(2,) or not np.isfinite(v).all():raise ValueError('invalid '+name)
    return v


def exchange(q, weights, hull_velocity, hull_mass, density, area, drag, dt):
    """Exact dissipative drag update for frozen depths/weights.

    A weighted fluid velocity drives the hull. The opposite impulse is
    distributed over cells, so total horizontal momentum is conserved.
    """
    mass=density*area*q[...,0]
    fluid=q[...,1:]/q[...,0,None]
    relative=np.sum(weights[...,None]*fluid,axis=(0,1))-hull_velocity
    inverse=1/hull_mass+np.sum(weights*weights/mass)
    impulse=relative*(-np.expm1(-drag*inverse*dt))/inverse
    out=q.copy()
    out[...,1:]-=weights[...,None]*impulse/(density*area)
    return out,hull_velocity+impulse/hull_mass,impulse


class HullBore2D(Bore2D):
    def __init__(self,width=12.,length=8.,duration=30.,cells_x=64,cells_z=48,
                 frames=96,depth=1.,amplitude=.12,gravity=9.81,foam_gain=1.,
                 playback='pingpong',hull=None):
        self.width=_scalar(width,2,100,'width');self.length=_scalar(length,2,100,'length')
        self.duration=_scalar(duration,.1,60,'duration');self.g=_scalar(gravity,1,20,'gravity')
        self.rest=_scalar(depth,.05,5,'depth');amplitude=_scalar(amplitude,0,self.rest*.65,'amplitude')
        self.foam_gain=_scalar(foam_gain,0,10,'foam gain')
        if playback not in ('forward','pingpong'):raise ValueError('invalid playback')
        self.playback=playback
        if (any(type(n) is not int for n in (cells_x,cells_z,frames)) or
            not 16<=cells_x<=192 or not 16<=cells_z<=192 or not 8<=frames<=240 or
            cells_x*cells_z*frames>1000000):
            raise ValueError('hull water cache budget')
        self.dx=self.width/cells_x;self.dz=self.length/cells_z;area=self.dx*self.dz
        self.shoreline=False;self.bed_height=0.;self.bed=np.zeros((cells_z,cells_x))
        opts={'center':[self.width/2,self.length/2],'velocity':[0.,0.],
              'mass_kg':160.,'radius_m':.65,'drag_kg_s':180.,'density_kg_m3':1000.}
        if hull is not None:
            if not isinstance(hull,dict) or set(hull)-set(opts):raise ValueError('invalid hull options')
            opts.update(hull)
        pos=_vec(opts['center'],'hull center');vel=_vec(opts['velocity'],'hull velocity')
        if np.linalg.norm(vel)>3:raise ValueError('initial hull speed exceeds budget')
        radius=_scalar(opts['radius_m'],max(self.dx,self.dz)*.5,min(self.width,self.length)*.2,'hull radius')
        mass=_scalar(opts['mass_kg'],1,100000,'hull mass')
        drag=_scalar(opts['drag_kg_s'],0,100000,'hull drag')
        density=_scalar(opts['density_kg_m3'],500,1500,'water density')
        bounds=np.array([self.width,self.length])
        def check_position(p):
            if np.any(p<radius) or np.any(p>bounds-radius):
                raise ValueError('hull leaves authored domain; enlarge domain or shorten motion')
        check_position(pos)
        x,z=np.meshgrid((np.arange(cells_x)+.5)*self.dx,(np.arange(cells_z)+.5)*self.dz)
        q=np.zeros((cells_z,cells_x,3))
        q[...,0]=self.rest+amplitude*np.cos(2*np.pi*x/self.width)*np.cos(2*np.pi*z/self.length)
        # One travelling initial mode, then genuine nonlinear evolution.
        q[...,1]=q[...,0]*amplitude*np.sqrt(self.g/self.rest)*np.cos(2*np.pi*x/self.width)
        def weights(p):
            w=np.exp(-.5*((x-p[0])**2+(z-p[1])**2)/radius**2)
            return w/w.sum()
        def total(q,v):
            return density*area*q[...,1:].sum(axis=(0,1))+mass*v
        def combined_energy(q,v):
            return density*energy(q,self.dx,self.dz,self.g)+.5*mass*float(v@v)
        initial_mass=q[...,0].sum()*area
        initial_momentum=total(q,vel)
        self.initial_energy=combined_energy(q,vel);last=self.initial_energy
        self.times=np.linspace(0,self.duration/(2 if playback=='pingpong' else 1),frames)
        states=[q.copy()];positions=[pos.copy()];velocities=[vel.copy()]
        impulses=[np.zeros(2)];cum_impulse=np.zeros(2)
        now=0.;steps=0;mass_error=0.;momentum_error=0.;max_energy_rise=0.
        for target in self.times[1:]:
            while now<target-1e-12:
                sx,sz=speeds(q,self.g)
                rate=sx.max()/self.dx+sz.max()/self.dz
                dt=min(target-now,.30/rate,.25*radius/max(np.linalg.norm(vel),.01))
                # Strang splitting: fluid half step, exact drag, fluid half step.
                q=advance(q,self.dx,self.dz,dt*.5,self.g)
                old=vel.copy()
                q,vel,impulse=exchange(q,weights(pos),vel,mass,density,area,drag,dt)
                pos=pos+.5*(old+vel)*dt;check_position(pos)
                # Recompute after exchange; reject rather than take an unstable step.
                sx,sz=speeds(q,self.g)
                if dt*.5*(sx.max()/self.dx+sz.max()/self.dz)>.4:
                    raise RuntimeError('post-exchange water CFL exceeded')
                q=advance(q,self.dx,self.dz,dt*.5,self.g)
                cum_impulse+=impulse;now+=dt;steps+=1
                if steps>8000:raise ValueError('coupled integration step budget')
            mass_error=max(mass_error,abs(float(q[...,0].sum()*area-initial_mass)))
            momentum_error=max(momentum_error,float(np.linalg.norm(total(q,vel)-initial_momentum)))
            e=combined_energy(q,vel);max_energy_rise=max(max_energy_rise,e-last)
            if e>last+1e-8*max(self.initial_energy,1):raise RuntimeError('coupled energy audit failed')
            last=e;states.append(q.copy());positions.append(pos.copy());velocities.append(vel.copy());impulses.append(cum_impulse.copy())
        scale=density*initial_mass*np.sqrt(self.g*self.rest)+mass*3
        if mass_error>1e-9*max(initial_mass,1) or momentum_error>1e-9*max(scale,1):
            raise RuntimeError('coupled conservation audit failed')
        self.cache=np.stack(states);self.positions=np.stack(positions);self.velocities=np.stack(velocities)
        self.impulses=np.stack(impulses);self.steps=steps;self.final_energy=last
        self.mass_error=mass_error;self.momentum_error=momentum_error;self.max_energy_rise=max_energy_rise

    def _hull_state(self,t):
        if not np.isfinite(t):raise ValueError('invalid hull time')
        p=t%self.duration if self.playback=='pingpong' else np.clip(t,0,self.duration)
        if self.playback=='pingpong':p=min(p,self.duration-p)
        f=p/self.times[-1]*(len(self.times)-1);i=min(int(f),len(self.times)-2);a=f-i
        return tuple(v[i]*(1-a)+v[i+1]*a for v in (self.positions,self.velocities,self.impulses))

    def pose(self,t,draft=.1):
        draft=_scalar(draft,0,5,'draft')
        pos,vel,_=self._hull_state(t)
        h,n,_=self.sample(*pos,t)
        # Use fixed +Z heading near rest; no invented yaw dynamics.
        forward=np.array([vel[0],0.,vel[1]]) if np.linalg.norm(vel)>1e-6 else np.array([0.,0.,1.])
        forward-=n*np.dot(forward,n);forward/=np.linalg.norm(forward)
        return np.array([pos[0],float(h)-draft,pos[1]]),np.column_stack([np.cross(n,forward),n,forward])

    def report(self):
        return {'solver':'nonlinear 2D Rusanov + conservative horizontal hull drag',
                'steps':self.steps,'waterMassAbsoluteErrorM3':self.mass_error,
                'combinedMomentumAbsoluteErrorKgMS':self.momentum_error,
                'initialEnergyJ':self.initial_energy,'finalEnergyJ':self.final_energy,
                'maximumSampledEnergyRiseJ':self.max_energy_rise,'playback':self.playback,
                'physicalValidation':False,'overturning':False,'sixDOF':False}
