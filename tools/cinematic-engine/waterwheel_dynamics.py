"""Reduced periodic undershot wheel dynamics, not a 3D fluid/rigid co-simulation.

Linearized hydraulic drag F=k*(u-r*omega), bearing drag and constant load.
The author chooses signed whole revolutions; solve the required mean water
speed, rather than silently forcing a measured flow to match a loop.
"""
import math

TAU=2*math.pi


class WheelDrive:
    def __init__(self, spec, revolutions, duration, default_cycles):
        required={'radius_m','inertia_kg_m2','drag_n_per_m_s'}
        optional={'bearing_n_m_s','load_n_m','ripple','ripple_cycles'}
        if not isinstance(spec,dict) or not required<=set(spec)<=required|optional:
            raise ValueError('wheel physics requires radius, inertia and linearized hydraulic drag')
        if type(revolutions) is not int or not 1<=abs(revolutions)<=120 or not math.isfinite(duration) or not .1<=duration<=120:
            raise ValueError('invalid periodic wheel duration or revolutions')
        def value(key,default,lo,hi):
            v=spec.get(key,default)
            if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:
                raise ValueError('invalid wheel physics '+key)
            return float(v)
        r=value('radius_m',None,.05,10)
        inertia=value('inertia_kg_m2',None,.01,100000)
        drag=value('drag_n_per_m_s',None,.1,100000)
        bearing=value('bearing_n_m_s',0,0,100000)
        load=value('load_n_m',0,0,100000)
        ripple=value('ripple',.12,0,.5)
        cycles=spec.get('ripple_cycles',default_cycles)
        if type(cycles) is not int or not 1<=cycles<=120:
            raise ValueError('invalid wheel flow ripple cycles')
        self.duration=float(duration);self.revolutions=revolutions;self.cycles=cycles
        self.radius=r;self.inertia=inertia;self.drag=drag;self.bearing=bearing;self.load=load
        self.mean_omega=TAU*abs(revolutions)/duration
        damping=drag*r*r+bearing
        self.mean_speed=(damping*self.mean_omega+load)/(drag*r)
        self.ripple=ripple;self.frequency=TAU*cycles/duration
        lam=damping/inertia;forcing=drag*r*self.mean_speed*ripple/inertia
        den=lam*lam+self.frequency*self.frequency
        self.sin_coeff=forcing*lam/den
        self.cos_coeff=-forcing*self.frequency/den
        peak=math.hypot(self.sin_coeff,self.cos_coeff)
        if self.mean_speed*(1+ripple)>15 or self.mean_omega-peak<=0:
            raise ValueError('wheel loop requires unsupported flow speed or reverses')
        if self.mean_speed*(1-ripple)+1e-9<r*(self.mean_omega+peak):
            raise ValueError('wheel requires positive relative water speed throughout cycle')

    def flow_fraction(self,t):
        """Integral of normalized water velocity; exactly periodic at endpoints."""
        if not math.isfinite(t):raise ValueError('invalid wheel time')
        p=(t%self.duration)/self.duration
        return p+self.ripple*(1-math.cos(TAU*self.cycles*p))/(TAU*self.cycles)

    def state(self,t):
        if not math.isfinite(t):raise ValueError('invalid wheel time')
        t=t%self.duration
        q=self.frequency*t
        omega=self.mean_omega+self.sin_coeff*math.sin(q)+self.cos_coeff*math.cos(q)
        theta=self.mean_omega*t+(self.sin_coeff*(1-math.cos(q))+self.cos_coeff*math.sin(q))/self.frequency
        speed=self.mean_speed*(1+self.ripple*math.sin(q))
        water_torque=self.drag*self.radius*(speed-self.radius*omega)
        net=water_torque-self.bearing*omega-self.load
        direction=1 if self.revolutions>0 else -1
        return {'angle_rad':direction*theta,'angular_speed_rad_s':direction*omega,
                'angular_acceleration_rad_s2':direction*net/self.inertia,
                'water_speed_m_s':speed,'water_torque_n_m':direction*water_torque,
                'net_torque_n_m':direction*net}

    def rotation_phase(self,t):
        """Feed the existing rigid transform with the same signed integer revs."""
        return self.state(t)['angle_rad']/self.revolutions
