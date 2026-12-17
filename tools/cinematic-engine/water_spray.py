"""Deterministic projected ballistic droplets and impact ripples for authored water masks.
Metric ballistic approximation; not a volumetric fluid/optical simulation.
"""
import math
import cv2 as cv
import numpy as np

# launch speed m/s, maximum lifetime s, relative particle opacity
PROFILES = {'faucet': (1.2,.35,.55), 'millrace': (2.,.55,.65),
            'river': (.9,.45,.28), 'stream': (1.4,.4,.45),
            'waterfall': (3.4,.7,.72), 'fountain': (2.5,.65,.65), 'canal': (.6,.3,.22)}


def _mask(value):
    m=np.asarray(value,dtype=np.float32)
    if m.ndim!=2 or not 2<=m.shape[0]<=2160 or not 2<=m.shape[1]<=3840 or not np.isfinite(m).all() or np.any((m<0)|(m>1)):
        raise ValueError('invalid water effect mask')
    return m.copy()


def _point(value):
    p=np.asarray(value,dtype=float)
    if p.shape!=(2,) or not np.isfinite(p).all() or np.any((p<0)|(p>1)):
        raise ValueError('normalized XY origin required')
    return p


class WaterSpray:
    def __init__(self, mask, origin, profile='waterfall', duration=30., count=384,
                 metres_per_height=2., seed=1, opacity=.75, mist=.18):
        self.mask=_mask(mask);self.h,self.w=self.mask.shape
        if profile not in PROFILES:raise ValueError('unknown spray profile')
        if type(count) is not int or not 1<=count<=768 or type(seed) is not int or not 0<=seed<=2**32-1:
            raise ValueError('invalid particle count or seed')
        if not np.isfinite([duration,metres_per_height,opacity,mist]).all() or not .1<=duration<=120 or not .1<=metres_per_height<=100 or not 0<=opacity<=1 or not 0<=mist<=1:
            raise ValueError('invalid spray scale, duration or opacity')
        self.duration=float(duration);self.scale=self.h/metres_per_height;self.opacity=float(opacity);self.mist=float(mist)
        self.origin=_point(origin)*[self.w-1,self.h-1]
        speed,life,gain=PROFILES[profile];self.gain=gain
        rng=np.random.default_rng(seed)
        # Stratified emission times keep a sustained stream while avoiding a short repeating clip.
        self.birth=(np.arange(count)+rng.uniform(.05,.95,count))*self.duration/count
        self.vx=rng.uniform(-.75,.75,count)*speed
        self.vy=-rng.uniform(.35,1.,count)*speed
        self.life=np.minimum.reduce([np.full(count,life),-2*self.vy/9.81,np.full(count,self.duration*.45)])
        self.size=rng.uniform(.65,1.35,count)
        self.offset=rng.uniform(-.018,.018,count)*self.h

    def particles(self,t):
        if not math.isfinite(t):raise ValueError('invalid spray time')
        age=((t%self.duration)-self.birth)%self.duration
        active=age<self.life;idx=np.flatnonzero(active);a=age[active];life=self.life[active]
        x=self.origin[0]+self.offset[idx]+self.vx[idx]*a*self.scale
        y=self.origin[1]+(self.vy[idx]*a+.5*9.81*a*a)*self.scale
        vx=self.vx[idx]*self.scale;vy=(self.vy[idx]+9.81*a)*self.scale
        fade=np.sin(np.pi*a/life)**2
        return idx,np.column_stack([x,y]),np.column_stack([vx,vy]),fade

    def alpha(self,t):
        idx,pos,vel,fade=self.particles(t)
        canvas=np.zeros((self.h,self.w),np.uint8)
        # Keep brighter overlapping streaks instead of overwriting them with dimmer particles.
        for k in np.argsort(fade,kind='stable'):
            i,p,v,a=idx[k],pos[k],vel[k],fade[k]
            if a<.01:continue
            # Short shutter streaks; bounded integer subpixel coordinates.
            q=p-v/120.;radius=max(1,min(3,round(self.h/720*self.size[i])))
            if max(p[0],q[0])<-4 or min(p[0],q[0])>self.w+4 or max(p[1],q[1])<-4 or min(p[1],q[1])>self.h+4:continue
            cv.line(canvas,tuple(np.rint(q*16).astype(int)),tuple(np.rint(p*16).astype(int)),int(round(255*a)),radius,cv.LINE_AA,shift=4)
        a=canvas.astype(np.float32)/255
        if self.mist:
            sigma=max(.6,min(5.,self.h/320))
            a=np.maximum(a,cv.GaussianBlur(a,(0,0),sigma)*self.mist)
        return a*self.mask*self.opacity*self.gain

    def apply(self,bgr,t,duration):
        if bgr.shape!=(*self.mask.shape,3) or bgr.dtype!=np.uint8 or duration!=self.duration:raise ValueError('invalid spray target or duration')
        a=self.alpha(t)[...,None]
        return np.rint(bgr*(1-a)+np.array([220,232,240],np.float32)*a).clip(0,255).astype(np.uint8)


class ImpactRipples:
    """Elliptical outward travelling rings with bounded radii and smooth onset/decay."""
    def __init__(self,mask,origin,cycles=13,aspect=.35,opacity=.35):
        self.mask=_mask(mask);h,w=self.mask.shape;cx,cy=_point(origin)*[w-1,h-1]
        if type(cycles) is not int or not 1<=cycles<=120 or not np.isfinite([aspect,opacity]).all() or not .1<=aspect<=1 or not 0<=opacity<=1:
            raise ValueError('invalid impact ripple options')
        self.cycles=cycles;self.opacity=float(opacity)
        x=np.arange(w,dtype=np.float32)[None,:]-cx;y=(np.arange(h,dtype=np.float32)[:,None]-cy)/aspect
        self.r=np.hypot(x,y)/max(w,h)
        self.envelope=np.clip(self.r/.025,0,1)*np.exp(-5*self.r)

    def apply(self,bgr,t,duration):
        if bgr.shape!=(*self.mask.shape,3) or bgr.dtype!=np.uint8 or not math.isfinite(t) or not math.isfinite(duration) or duration<=0:
            raise ValueError('invalid impact target or time')
        p=t%duration/duration
        a=2*np.pi*(10*self.r-self.cycles*p);b=2*np.pi*(17*self.r-(self.cycles+1)*p)
        detail=(.8*np.sin(a)+.2*np.sin(b))*self.envelope*self.mask*self.opacity
        return np.rint(bgr.astype(np.float32)+detail[...,None]*np.array([22,20,17],np.float32)).clip(0,255).astype(np.uint8)
