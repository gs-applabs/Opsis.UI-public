"""Metric 3-D ballistic spray for photographic plate recipes.

Camera-space independent droplets with gravity, air drag and a horizontal
impact plane. Analytic periodic emission, no state accumulation, no full CFD.
"""
import math
import numpy as np
from water_spray import WaterSpray, PROFILES


class SpatialWaterSpray(WaterSpray):
    def __init__(self, mask, origin, profile='waterfall', duration=30., count=384,
                 metres_per_height=2., seed=1, opacity=.75, mist=.18, *, spatial):
        super().__init__(mask, origin, profile, duration, count,
                         metres_per_height, seed, opacity, mist)
        defaults={'camera_distance_m': 5., 'impact_drop_m': .25,
                  'depth_spread_m': .12, 'air_drag_per_s': .35}
        if not isinstance(spatial,dict) or set(spatial)-set(defaults):
            raise ValueError('invalid spatial spray options')
        defaults.update(spatial)
        bounds={'camera_distance_m':(.5,100.), 'impact_drop_m':(0.,5.),
                'depth_spread_m':(0.,2.), 'air_drag_per_s':(0.,4.)}
        for key,(lo,hi) in bounds.items():
            value=defaults[key]
            if type(value) not in (int,float) or not math.isfinite(value) or not lo<=value<=hi:
                raise ValueError('invalid spatial spray '+key)
        distance=defaults['camera_distance_m']
        self.drag=defaults['air_drag_per_s']
        self.drop=defaults['impact_drop_m']
        rng=np.random.default_rng(np.random.SeedSequence([seed, 158]))
        speed,limit,_=PROFILES[profile]
        self.focal=self.scale*distance
        self.v0=np.column_stack((self.vx,self.vy,rng.uniform(-.6,.6,count)*speed))
        self.xyz0=np.column_stack((self.offset/self.scale,np.zeros(count),
                                  distance+rng.uniform(-1,1,count)*defaults['depth_spread_m']))
        # Project around the ROI's optical centre; solve source coordinates so
        # all depths share the same authored screen-space emission location.
        self.centre=np.array([(self.w-1)/2,(self.h-1)/2])
        self.xyz0[:,:2]+=(self.origin-self.centre)[None,:]*self.xyz0[:,2,None]/self.focal
        self.plane_y=(self.origin[1]-self.centre[1])*distance/self.focal+self.drop
        drop=self.plane_y-self.xyz0[:,1]
        if np.any(drop<0):raise ValueError('emission below impact plane')
        max_life=min(2.,max(limit, .3)*2.,self.duration*.45)
        # Keep the entire possible trajectory in front of the near plane.
        if np.any(self.xyz0[:,2]+np.minimum(self.v0[:,2],0)*max_life<=.15):
            raise ValueError('spatial spray may cross camera near plane')
        # Solve the first descending intersection, with drag, by bounded
        # bisection. A droplet that does not hit in time expires in the air.
        lo=np.zeros(count);hi=np.full(count,max_life)
        def height(t):
            a,b=self._coefficients(t)
            return self.v0[:,1]*a+9.81*b
        hit=height(hi)>=drop
        for _ in range(32):
            mid=(lo+hi)*.5
            above=height(mid)<drop
            lo=np.where(above,mid,lo);hi=np.where(above,hi,mid)
        self.life=np.where(hit,hi,max_life)
        self.hit=hit

    def _coefficients(self,t):
        t=np.asarray(t,dtype=float)
        if self.drag<1e-6:return t,.5*t*t
        a=-np.expm1(-self.drag*t)/self.drag
        b=(t-a)/self.drag
        return a,b

    def positions_at_age(self,indices,age):
        """Return camera-space metric positions and velocities."""
        idx=np.asarray(indices)
        t=np.asarray(age,dtype=float)
        if (idx.ndim!=1 or idx.dtype.kind not in 'iu' or t.shape!=idx.shape
                or np.any(idx<0) or np.any(idx>=len(self.birth))
                or not np.isfinite(t).all() or np.any(t<0) or np.any(t>self.life[idx]+1e-8)):
            raise ValueError('invalid droplet ages or indices')
        a,b=self._coefficients(t)
        xyz=self.xyz0[idx]+self.v0[idx]*a[:,None]
        xyz[:,1]+=9.81*b
        vel=self.v0[idx]*np.exp(-self.drag*t[:,None])
        vel[:,1]+=9.81*a
        return xyz,vel

    def impact_events(self):
        """Deterministic local impact position, phase and velocity; no fake CFD."""
        idx=np.flatnonzero(self.hit)
        xyz,vel=self.positions_at_age(idx,self.life[idx])
        return {'indices':idx,'phaseSeconds':(self.birth[idx]+self.life[idx])%self.duration,
                'positionM':xyz,'velocityMPerS':vel}

    def particles(self,t):
        if not math.isfinite(t):raise ValueError('invalid spray time')
        age=((t%self.duration)-self.birth)%self.duration
        idx=np.flatnonzero(age<self.life)
        a=age[idx]
        xyz,vel=self.positions_at_age(idx,a)
        z=xyz[:,2,None]
        # Quotient-rule derivative of perspective projection for streaks.
        pos=self.centre+self.focal*xyz[:,:2]/z
        speed=self.focal*(vel[:,:2]*z-xyz[:,:2]*vel[:,2,None])/(z*z)
        fade=np.sin(np.pi*a/self.life[idx])**2
        return idx,pos,speed,fade
