"""Author-masked directional water animation; no texture warping outside water.
Screen-space travelling detail, gravity-inspired acceleration and impact foam.
Not a 3D fluid solver or a measured discharge/torque model.
"""
import math
import numpy as np

# spatial bands, cycles per loop, acceleration, contrast, foam gain
PROFILES = {
    'faucet': (9, 17, 3.0, 20., .20),
    'millrace': (12, 11, .8, 24., .35),
    'river': (7, 5, 0., 12., .08),
    'stream': (12, 9, .3, 20., .22),
    'waterfall': (18, 19, 5., 35., .65),
    'fountain': (11, 13, 0., 23., .30),
    'canal': (8, 5, 0., 10., .04),
}
TAU = 2*math.pi


def path_fields(width, height, path):
    """Project pixels onto an ordered polyline, returning arc and signed cross distance."""
    if type(width) is not int or type(height) is not int or not 1<=width<=3840 or not 1<=height<=2160:
        raise ValueError('invalid water workspace')
    points = np.array(path,dtype=float,copy=True)
    if (points.ndim!=2 or points.shape[1]!=2 or not 2<=len(points)<=16
        or not np.isfinite(points).all() or np.any((points<0)|(points>1))):
        raise ValueError('water path requires 2..16 normalized XY points')
    points *= np.array([max(width-1,1),max(height-1,1)])
    vectors=np.diff(points,axis=0);length=np.linalg.norm(vectors,axis=1)
    if np.any(length<1e-6):raise ValueError('duplicate water path point')
    total=float(length.sum());prefix=np.r_[0.,np.cumsum(length)]
    along=np.empty((height,width),np.float32);cross=np.empty_like(along)
    x=np.arange(width,dtype=np.float32)[None,:]
    for top in range(0,height,128):
        bottom=min(top+128,height);y=np.arange(top,bottom,dtype=np.float32)[:,None]
        best=np.full((bottom-top,width),np.inf,np.float32)
        a=np.zeros_like(best);c=np.zeros_like(best)
        for i,(start,delta,n) in enumerate(zip(points[:-1],vectors,length)):
            dx=x-start[0];dy=y-start[1]
            u=np.clip((dx*delta[0]+dy*delta[1])/(n*n),0,1)
            dist=(dx-u*delta[0])**2+(dy-u*delta[1])**2
            take=dist<best
            a=np.where(take,(prefix[i]+u*n)/total,a)
            c=np.where(take,(delta[0]*dy-delta[1]*dx)/(n*total),c)
            best=np.minimum(best,dist)
        along[top:bottom]=a;cross[top:bottom]=c
    return along,cross


def travel_coordinate(s, acceleration):
    """Monotone travel-time proxy with increasing downstream phase velocity."""
    return 2*s/(1+np.sqrt(1+acceleration*s))


class WaterFlow:
    def __init__(self, mask, path, profile='river', cycles=None, opacity=.8, impact_mask=None):
        mask=np.asarray(mask,dtype=np.float32)
        if mask.ndim!=2 or not np.isfinite(mask).all() or np.any((mask<0)|(mask>1)) or not np.any(mask>0):
            raise ValueError('invalid water mask')
        if profile not in PROFILES:raise ValueError('unknown water profile')
        bands,default,accel,contrast,foam=PROFILES[profile]
        cycles=default if cycles is None else cycles
        if type(cycles) is not int or not 1<=cycles<=120 or type(opacity) not in (int,float) or not math.isfinite(opacity) or not 0<=opacity<=1:
            raise ValueError('invalid water flow rate or opacity')
        points=np.asarray(path,dtype=float)
        self.along,self.cross=path_fields(mask.shape[1],mask.shape[0],points.copy())
        if profile in ('faucet','waterfall') and (np.any(np.diff(points[:,1])<0) or points[-1,1]<=points[0,1]):
            raise ValueError('falling water path must descend')
        self.mask=mask.copy();self.opacity=float(opacity);self.profile=profile;self.cycles=cycles
        self.contrast=contrast;self.foam_gain=foam;self.wheel_drive=None
        self.spatial=TAU*bands*travel_coordinate(self.along,accel)
        # Separate, author-provided impact area; no foam painted on rock or pipe.
        if impact_mask is None:
            self.impact=np.clip((self.along-.82)/.18,0,1)*self.mask
        else:
            impact=np.asarray(impact_mask,dtype=np.float32)
            if impact.shape!=mask.shape or not np.isfinite(impact).all() or np.any((impact<0)|(impact>mask+1e-6)):
                raise ValueError('impact mask must lie within water mask')
            self.impact=impact.copy()
        self.impact=np.clip(np.divide(self.impact,self.mask,out=np.zeros_like(self.mask),where=self.mask>0),0,1)
    def flow_phase(self,t,duration):
        """One phase clock for the water, its wakes and any coupled wheel."""
        if not math.isfinite(t) or not math.isfinite(duration) or duration<=0:
            raise ValueError('invalid water time')
        if self.wheel_drive is not None and duration!=self.wheel_drive.duration:raise ValueError('wheel/flow duration mismatch')
        return (t%duration)/duration if self.wheel_drive is None else self.wheel_drive.flow_fraction(t)

    def fields(self,t,duration):
        p=self.flow_phase(t,duration)
        # Both coprime temporal frequencies travel downstream; no reversed clip.
        a=self.spatial-TAU*self.cycles*p
        b=1.73*self.spatial+TAU*5*self.cross-TAU*(self.cycles+1)*p
        detail=.60*np.sin(a+0.20*np.sin(b))+.27*np.sin(b)+.13*np.cos(2*b+a)
        foam=np.clip((np.sin(a)*np.sin(b)-.10)*1.3,0,1)*self.impact*self.foam_gain
        return detail,foam
    def apply(self,bgr,t,duration):
        if bgr.dtype!=np.uint8 or bgr.shape!=(*self.mask.shape,3):
            raise ValueError('expected BGR8 water target')
        detail,foam=self.fields(t,duration)
        src=bgr.astype(np.float32)
        target=np.clip(src+detail[...,None]*self.contrast,0,255)
        target=target*(1-foam[...,None])+np.array([220,232,238],np.float32)*foam[...,None]
        gain=self.mask[...,None]*self.opacity
        return np.rint(src+(target-src)*gain).clip(0,255).astype(np.uint8)


def wheel_motion(revolutions,axis):
    """Phase-lock an authored wheel to its millrace; no simulated torque."""
    if type(revolutions) is not int or not 1<=abs(revolutions)<=120:
        raise ValueError('wheel needs signed integer revolutions per loop')
    a=np.asarray(axis,dtype=float)
    if a.shape!=(3,) or not np.isfinite(a).all() or np.linalg.norm(a)<1e-10:
        raise ValueError('invalid wheel axis')
    return {'revolutions':revolutions,'axis':a.tolist(),'translation':[0,0,0]}
