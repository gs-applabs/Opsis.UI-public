"""Optional reduced two-reactant fire model for cinematic authoring, not CFD.
Dimensionless two-stage species mass, conservative periodic transport, thermal buoyancy.
"""
import numpy as np


def reaction(fuel, oxygen, heat, dt):
    """One mass-balanced step: F + O -> products, with unit mass ratio."""
    fuel, oxygen, heat = (np.asarray(x, dtype=np.float64) for x in (fuel, oxygen, heat))
    if fuel.shape != oxygen.shape or fuel.shape != heat.shape or any(not np.isfinite(x).all() or np.any(x < 0) for x in (fuel, oxygen, heat)) or not np.isfinite(dt) or not 0 < dt <= .2:
        raise ValueError('invalid reaction state')
    rate = 3 * np.clip((heat-.25)/.75, 0, 1)
    burned = np.minimum(fuel, oxygen) * (-np.expm1(-rate*dt))
    return fuel-burned, oxygen-burned, 2*burned, heat+3*burned


def oxidize_intermediate(intermediate, oxygen, heat, dt):
    """Reduced second reaction: intermediate + O -> final products."""
    intermediate, oxygen, heat = (np.asarray(x, dtype=np.float64) for x in (intermediate, oxygen, heat))
    if intermediate.shape != oxygen.shape or intermediate.shape != heat.shape or any(not np.isfinite(x).all() or np.any(x < 0) for x in (intermediate, oxygen, heat)) or not np.isfinite(dt) or not 0 < dt <= .2:
        raise ValueError('invalid intermediate state')
    rate = np.clip((heat-.5)/1.5, 0, 1)
    converted = np.minimum(intermediate, oxygen) * (-np.expm1(-rate*dt))
    return intermediate-converted, oxygen-converted, 2*converted, heat+converted


def transport(q, velocity, dt):
    """Conservative donor-cell transport, periodic cell-centred unit grid."""
    q = np.asarray(q, dtype=np.float64)
    u = np.asarray(velocity, dtype=np.float64)
    if q.ndim != 3 or u.shape != (3,*q.shape) or not np.isfinite(q).all() or np.any(q < 0) or not np.isfinite(u).all() or not np.isfinite(dt) or not 0 < dt <= .2:
        raise ValueError('invalid transport state')
    faces = [(u[a]+np.roll(u[a],-1,axis=a))*.5 for a in range(3)]
    outgoing = sum(np.maximum(v,0)+np.maximum(-np.roll(v,1,axis=a),0) for a,v in enumerate(faces))
    if dt*outgoing.max() > .9:
        raise ValueError('transport CFL exceeded')
    result = q.copy()
    for a,v in enumerate(faces):
        flux = np.maximum(v,0)*q+np.minimum(v,0)*np.roll(q,-1,axis=a)
        result -= dt*(flux-np.roll(flux,1,axis=a))
    if np.min(result) < -1e-10 or not np.isfinite(result).all():
        raise RuntimeError('invalid transported state')
    return np.maximum(result,0)


class ReactiveFire:
    def __init__(self, shape=(12,16,16), dt=.08):
        if len(shape)!=3 or any(type(n) is not int or n<8 for n in shape) or np.prod(shape)>65536 or not np.isfinite(dt) or not 0<dt<=.1:
            raise ValueError('invalid reactive grid')
        self.shape=tuple(shape);self.dt=dt
        self.fuel=np.zeros(shape);self.oxygen=np.ones(shape);self.intermediate=np.zeros(shape);self.products=np.zeros(shape);self.heat=np.zeros(shape)
        self.u=np.zeros((3,*shape));self.coords=np.indices(shape,dtype=np.float64)
        self.k=[]
        for axis,n in enumerate(shape):
            k=2*np.pi*np.fft.fftfreq(n)
            if n%2==0:k[n//2]=0
            self.k.append(k.reshape(tuple(n if i==axis else 1 for i in range(3))))
        self.k2=sum(k*k for k in self.k)
        self.initial_mass=float(self.oxygen.sum());self.injected=0.;self.vented=0.;self.max_mass_error=0.

    def project(self,u):
        modes=np.fft.fftn(u,axes=(1,2,3));dot=sum(k*v for k,v in zip(self.k,modes))
        correction=np.divide(dot,self.k2,out=np.zeros_like(dot),where=self.k2>0)
        return np.stack([np.fft.ifftn(v-k*correction).real for k,v in zip(self.k,modes)])

    def step(self, source, ignition, *, ventilation=None, wind=None):
        source, ignition=(np.asarray(q,dtype=np.float64) for q in (source,ignition))
        if any(q.shape!=self.shape or not np.isfinite(q).all() or np.any(q<0) or np.any(q>4) for q in (source,ignition)):
            raise ValueError('invalid source')
        dt=self.dt
        # Ventilation is an explicit reservoir exchange, not periodic transport
        # misrepresented as fresh air. Rates are fractional exchange per unit time.
        if ventilation is not None:
            ventilation=np.asarray(ventilation,dtype=float)
            if ventilation.shape!=self.shape or not np.isfinite(ventilation).all() or np.any((ventilation<0)|(ventilation>8)):
                raise ValueError('invalid ventilation rate')
        if wind is not None:
            wind=np.asarray(wind,dtype=float)
            if wind.shape!=(3,) or not np.isfinite(wind).all() or np.linalg.norm(wind)>3:
                raise ValueError('invalid grid wind')
        fuel=self.fuel+source*dt;heat=self.heat+ignition*dt
        oxygen=self.oxygen
        intermediate=self.intermediate;products=self.products
        vented=self.vented
        if ventilation is not None:
            before=float(fuel.sum()+oxygen.sum()+intermediate.sum()+products.sum())
            keep=np.exp(-ventilation*dt)
            fuel=fuel*keep;oxygen=1+(oxygen-1)*keep
            intermediate=intermediate*keep;products=products*keep;heat=heat*keep
            vented+=float(fuel.sum()+oxygen.sum()+intermediate.sum()+products.sum())-before
        fuel,oxygen,formed,heat=reaction(fuel,oxygen,heat,dt)
        intermediate,oxygen,formed_products,heat=oxidize_intermediate(intermediate+formed,oxygen,heat,dt)
        products=products+formed_products
        u=self.u*np.exp(-.4*dt);u[1]-=dt*(.7*heat-.1*(intermediate+products))
        if wind is not None:
            u+=wind[:,None,None,None]*(-np.expm1(-.4*dt))
        u=self.project(u)
        # Bounded global substeps instead of velocity clipping or hidden mass loss.
        sub=max(1,int(np.ceil(dt*np.max(np.sum(np.abs(u),axis=0))*2/.9)))
        if sub>32:raise RuntimeError('transport substep budget exceeded')
        for _ in range(sub):
            fuel,oxygen,intermediate,products,heat=(transport(q,u,dt/sub) for q in (fuel,oxygen,intermediate,products,heat))
        heat*=np.exp(-.55*dt)
        injected=self.injected+float(source.sum()*dt)
        err=abs(float(fuel.sum()+oxygen.sum()+intermediate.sum()+products.sum())-self.initial_mass-injected-vented)
        if err>1e-9*max(self.initial_mass+injected+abs(vented),1):raise RuntimeError('species mass audit failed')
        self.fuel,self.oxygen,self.intermediate,self.products,self.heat,self.u=fuel,oxygen,intermediate,products,heat,u
        self.injected=injected;self.vented=vented;self.max_mass_error=max(self.max_mass_error,err)
        return np.stack([.18*intermediate+.04*products,heat]).astype(np.float32)


class ReactiveFireLoop:
    """Explicit artistic crossfade loop, compatible with project_fire's two channels."""
    def __init__(self,shape=(12,16,16),frames=48,seed=1):
        if type(frames) is not int or not 16<=frames<=120 or len(shape)!=3 or any(type(n) is not int or n<8 for n in shape) or np.prod(shape)*frames*2>4_000_000:
            raise ValueError('reactive cache budget')
        f=ReactiveFire(shape);z,y,x=f.coords;nz,ny,nx=shape
        rng=np.random.default_rng(seed);cx=nx*(.5+rng.uniform(-.05,.05))
        source=np.exp(-((x-cx)/(nx*.13))**2-((y-ny*.76)/(ny*.1))**2-((z-nz*.5)/(nz*.18))**2)
        overlap=frames//4;warm=frames//2;clip=[]
        for i in range(warm+frames+overlap):
            q=f.step(source*(1+.2*np.sin(i*.27)),source*2)
            if i>=warm:clip.append(q)
        self.cache=np.stack(clip[:frames]);a=np.linspace(0,1,overlap,dtype=np.float32);a=(a*a*(3-2*a))[:,None,None,None,None]
        self.cache[:overlap]=np.stack(clip[frames:])*(1-a)+self.cache[:overlap]*a
        self.mass_error=f.max_mass_error
    def sample(self,t,duration):
        if not np.isfinite([t,duration]).all() or duration<=0:raise ValueError('invalid fire time')
        p=t/duration%1*len(self.cache);i=int(p);a=p-i
        return self.cache[i]*(1-a)+self.cache[(i+1)%len(self.cache)]*a


def _number(value,lo,hi,label):
    if type(value) not in (int,float) or not np.isfinite(value) or not lo<=value<=hi:
        raise ValueError('invalid '+label)
    return float(value)


def _vector(value,lo,hi,label):
    if not isinstance(value,(tuple,list)) or len(value)!=3:
        raise ValueError('invalid '+label)
    return np.array([_number(x,lo,hi,label) for x in value])


class AuthoredReactiveFireLoop(ReactiveFireLoop):
    """Multiple authored burners and fresh-air/exhaust regions.

    Uses the existing reactive transport and linear-radiance renderer.
    Playback crossfade is artistic; no physical periodicity is asserted.
    """
    def __init__(self,shape=(12,16,16),frames=48,seed=1,*,settings):
        if (len(shape)!=3 or any(type(n) is not int or n<8 for n in shape) or
            type(frames) is not int or not 16<=frames<=120 or np.prod(shape)*frames*2>4000000 or
            type(seed) is not int or not 0<=seed<=2**32-1):
            raise ValueError('authored fire cache budget')
        if not isinstance(settings,dict) or set(settings)-{'emitters','vents','wind','wind_gust','dt'}:
            raise ValueError('invalid authored fire options')
        emitters=settings.get('emitters');vents=settings.get('vents',[])
        if not isinstance(emitters,list) or not 1<=len(emitters)<=8 or not isinstance(vents,list) or len(vents)>6:
            raise ValueError('one to eight burners, up to six vents')
        f=ReactiveFire(shape,dt=_number(settings.get('dt',.08),.01,.1,'time step'))
        coords=(f.coords+.5)/np.asarray(shape)[:,None,None,None]
        def gaussian(center,sigma):
            c=_vector(center,0,1,'center')
            s=_vector(sigma,.02,.5,'spread')
            return np.exp(-.5*np.sum(((coords-c[:,None,None,None])/s[:,None,None,None])**2,axis=0))
        rng=np.random.default_rng(seed)
        burners=[]
        for item in emitters:
            if not isinstance(item,dict) or set(item)-{'center','sigma','fuel','ignition','pulsation','cycles','phase'} or not {'center','sigma'}<=set(item):
                raise ValueError('invalid emitter fields')
            field=gaussian(item['center'],item['sigma'])
            fuel=_number(item.get('fuel',1.),0,4,'fuel')
            ignition=_number(item.get('ignition',2.),0,4,'ignition')
            pulse=_number(item.get('pulsation',.15),0,.8,'pulsation')
            cycles=item.get('cycles',2)
            if type(cycles) is not int or not 1<=cycles<=16:raise ValueError('invalid burner cycles')
            # Always consume the original seeded draw to keep subsequent
            # legacy emitters stable when an explicit phase is supplied.
            random_phase=float(rng.uniform(0,2*np.pi))
            phase=2*np.pi*_number(item['phase'],0,1,'burner phase') if 'phase' in item else random_phase
            burners.append((field,fuel,ignition,pulse,cycles,phase))
        # Do not silently clamp overlapping sources, because this changes the
        # authored mass input. The original integrator accepts rates <=4.
        fuel_peak=sum(field*fuel*(1+pulse) for field,fuel,ig,pulse,cy,phase in burners)
        ignition_peak=sum(field*ig*(1+pulse) for field,fuel,ig,pulse,cy,phase in burners)
        if fuel_peak.max()>4 or ignition_peak.max()>4:raise ValueError('overlapping burner rate exceeds solver budget')
        vent_fields=[];ventilation_peak=np.zeros(shape)
        for vent in vents:
            if not isinstance(vent,dict) or not {'center','sigma','rate'}<=set(vent)<= {'center','sigma','rate','pulsation','cycles','phase'}:
                raise ValueError('invalid vent fields')
            field=gaussian(vent['center'],vent['sigma'])*_number(vent['rate'],0,8,'vent rate')
            pulse=_number(vent.get('pulsation',0),0,1,'vent pulsation')
            cycles=vent.get('cycles',1)
            if type(cycles) is not int or not 1<=cycles<=16:raise ValueError('invalid vent cycles')
            phase=2*np.pi*_number(vent.get('phase',0),0,1,'vent phase')
            vent_fields.append((field,pulse,cycles,phase))
            ventilation_peak+=field*(1+pulse)
        if ventilation_peak.max()>8:raise ValueError('overlapping vent rate exceeds solver budget')
        wind=_vector(settings.get('wind',[0,0,0]),-3,3,'wind')
        gust=settings.get('wind_gust',{})
        if not isinstance(gust,dict) or set(gust)-{'vector','cycles','phase'}:
            raise ValueError('invalid wind gust')
        gust_vector=_vector(gust.get('vector',[0,0,0]),-3,3,'gust vector')
        gust_cycles=gust.get('cycles',1)
        if type(gust_cycles) is not int or not 1<=gust_cycles<=16:raise ValueError('invalid gust cycles')
        gust_phase=2*np.pi*_number(gust.get('phase',0),0,1,'gust phase')
        # The maximum norm of wind+s*gust over -1<=s<=1 occurs at an endpoint.
        if max(np.linalg.norm(wind+gust_vector),np.linalg.norm(wind-gust_vector))>3:
            raise ValueError('wind/gust speed exceeds solver budget')
        overlap=frames//4;warm=frames//2;clip=[]
        for i in range(warm+frames+overlap):
            source=np.zeros(shape);ignition=np.zeros(shape)
            for field,fuel,ig,pulse,cy,phase in burners:
                gain=1+pulse*np.sin(2*np.pi*cy*i/frames+phase)
                source+=field*fuel*gain;ignition+=field*ig*gain
            ventilation=np.zeros(shape)
            for field,pulse,cycles,phase in vent_fields:
                ventilation+=field*(1+pulse*np.sin(2*np.pi*cycles*i/frames+phase))
            frame_wind=wind+gust_vector*np.sin(2*np.pi*gust_cycles*i/frames+gust_phase)
            state=f.step(source,ignition,ventilation=ventilation,wind=frame_wind)
            if i>=warm:clip.append(state)
        self.cache=np.stack(clip[:frames])
        a=np.linspace(0,1,overlap,dtype=np.float32);a=(a*a*(3-2*a))[:,None,None,None,None]
        self.cache[:overlap]=np.stack(clip[frames:])*(1-a)+self.cache[:overlap]*a
        self.mass_error=f.max_mass_error
        self.net_reservoir_exchange=f.vented
        self.fuel_injected=f.injected
        self.emitter_count=len(burners);self.vent_count=len(vents)
        self.pulsed_vents=sum(pulse>0 for _,pulse,_,_ in vent_fields)
        self.periodic_gust=bool(np.any(gust_vector!=0))

    def report(self):
        return {'model':'authored reactive fire with reservoir exchange',
                'emitters':self.emitter_count,'vents':self.vent_count,
                'pulsedVents':self.pulsed_vents,'periodicWindGust':self.periodic_gust,
                'fuelInjected':self.fuel_injected,'netReservoirSpeciesMass':self.net_reservoir_exchange,
                'maximumSpeciesMassError':self.mass_error,
                'playback':'artistic crossfade','physicalValidation':False}
