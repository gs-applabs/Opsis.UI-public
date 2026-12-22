"""Authorable natural-phenomenon plate layers; deterministic visual models.
No geophysical, meteorological or explosive-process simulation is asserted.
All coordinates and velocities are normalized artistic scene parameters.
"""
import math
import cv2 as cv
import numpy as np
from pbr_scene import srgb_to_linear,linear_to_srgb

PROFILES=('volcano','tornado','waterspout','dust_devil','cyclone','lightning','avalanche','landslide','ash_fall','lava_flow','fireball','ground_fog','low_cloud','rain','snow')
def number(v,lo,hi,label):
    if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:raise ValueError('invalid '+label)
    return float(v)

class NaturalPhenomenon:
    def __init__(self,mask,kind,*,seed=1,cycles=2,opacity=.8,origin=(.5,.85),count=320,wind=.15):
        m=np.asarray(mask,np.float32)
        if m.ndim!=2 or min(m.shape)<2 or max(m.shape)>3840 or m.size>3840*2160 or not np.isfinite(m).all() or np.any((m<0)|(m>1)):raise ValueError('invalid phenomenon mask')
        if kind not in PROFILES or type(seed) is not int or not 0<=seed<=2**32-1 or type(cycles) is not int or not 1<=cycles<=16 or type(count) is not int or not 16<=count<=768:raise ValueError('invalid phenomenon settings')
        self.mask=m.copy();self.h,self.w=m.shape;self.kind=kind;self.cycles=cycles
        self.opacity=number(opacity,0,1,'opacity');self.wind=number(wind,-.5,.5,'wind')
        if not isinstance(origin,(list,tuple)) or len(origin)!=2:raise ValueError('invalid origin')
        self.origin=np.array([number(q,0,1,'origin') for q in origin])
        rng=np.random.default_rng(seed)
        self.birth=(np.arange(count)+rng.uniform(.05,.95,count))/count
        self.rand=rng.random((count,5));self.theta=rng.uniform(0,2*np.pi,count)
        # Work on a bounded field; particle drawing is separately bounded.
        self.gw=min(512,self.w);self.gh=min(384,self.h)
        self.y,self.x=np.meshgrid(np.linspace(0,1,self.gh,dtype=np.float32),np.linspace(0,1,self.gw,dtype=np.float32),indexing='ij')
        self.noise=cv.resize(rng.random((32,32),dtype=np.float32),(self.gw,self.gh),interpolation=cv.INTER_CUBIC)
        self.noise2=cv.resize(rng.random((13,13),dtype=np.float32),(self.gw,self.gh),interpolation=cv.INTER_CUBIC)
        self.bolt=np.column_stack([np.linspace(0,1,13),rng.uniform(-1,1,13)])
        self.bolt[[0,-1],1]=0

    def _grain(self,x,y,p):
        u=(x%1*self.gw).astype(np.float32);v=((y+p)%1*self.gh).astype(np.float32)
        a=cv.remap(self.noise,u,v,cv.INTER_LINEAR,borderMode=cv.BORDER_WRAP)
        # Independent periodic coordinates: scaling a wrapped coordinate by a
        # fractional factor introduces an artificial seam at the wrap boundary.
        u2=((2*x+.37)%1*self.gw).astype(np.float32)
        v2=((2*(y+p)+.19)%1*self.gh).astype(np.float32)
        b=cv.remap(self.noise2,u2,v2,cv.INTER_LINEAR,borderMode=cv.BORDER_WRAP)
        return np.clip(.65*a+.35*b,0,1)

    def light_signal(self,p):
        """Normalized artistic emission driver shared by visual and light tracks."""
        if not math.isfinite(p):raise ValueError('invalid phenomenon light phase')
        p=p%1
        if self.kind=='lightning':
            return max(0,1-abs(p-.35)/.035)+.6*max(0,1-abs(p-.43)/.025)
        if self.kind=='volcano':return .6+.4*np.cos(2*np.pi*p)
        if self.kind=='lava_flow':return .7+.3*np.cos(2*np.pi*p)
        if self.kind=='fireball':return np.sin(np.pi*p)**2*(1-p)
        raise ValueError('phenomenon has no authored light signal')

    def fields(self,p):
        x=self.x-self.origin[0];y=self.origin[1]-self.y;a=2*np.pi*p
        grain=self._grain(self.x+.08*np.sin(7*self.y+a),self.y,p)
        rho=np.zeros_like(x);hot=np.zeros_like(x);kind=self.kind
        if kind=='volcano':
            # Ascending expanding ash column with umbrella cap and crater glow.
            axis=self.wind*y+.055*np.sin(8*y+a)*y
            radius=.045+.29*np.clip(y,0,1)
            plume=np.exp(-((x-axis)/radius)**2)*np.clip(y*18,0,1)*np.clip((1-y)*5,0,1)
            cap=np.exp(-((x-self.wind*.7)/.36)**2-((y-.68)/.13)**2)
            rho=(plume+.7*cap)*(.25+1.4*grain)
            hot=np.exp(-(x/.12)**2-(y/.08)**2)*self.light_signal(p)
        elif kind in ('tornado','waterspout','dust_devil'):
            z=np.clip(y,0,1);axis=.12*np.sin(4*z+a)*z+self.wind*z
            radius=.035+.20*z**1.4
            q=(x-axis)/radius
            bands=.65+.35*np.sin(19*q-24*z-2*a)
            rho=np.exp(-q*q)*bands*(.35+grain)*np.clip(y*14,0,1)*np.clip((1-y)*12,0,1)
            rho+=.55*np.exp(-(x/.19)**2-(y/.065)**2)*grain
        elif kind=='cyclone':
            radius=np.hypot(x,y);theta=np.arctan2(y,x)
            spiral=.5+.5*np.cos(5*theta+23*radius-5*a)
            rho=np.exp(-((radius-.28)/.24)**2)*np.clip(radius/.11- .5,0,1)*spiral**2*(.5+grain)
        elif kind in ('avalanche','landslide'):
            # Descending rolling front within a fixed, authored slope mask.
            front=.18+.52*p
            fall=self.y-front
            ridge=np.exp(-(fall/.12)**2)*np.exp(-((x-self.wind*self.y)/(.18+.25*self.y))**2)
            rho=ridge*(.5+grain)*np.sin(np.pi*p)**2
        elif kind in ('ground_fog','low_cloud'):
            # Separate two periodic advected fields with distinct scale/phase.
            # Crosswind is a whole normalized traversal per cycle; direction
            # follows the authored sign. Smooth oscillation handles zero wind.
            travel=(1 if self.wind>=0 else -1)*p if self.wind else 0.
            drift=self.wind*.16*np.sin(a)
            u=self.x+travel+drift+.04*np.sin(7*self.y+a)
            v=self.y+.025*np.cos(a+5*self.x)
            coarse=self._grain(u,v,0)
            fine=self._grain(2*u+.13*np.sin(a),2*v+.13*np.cos(a),0)
            cloud=np.clip((.7*coarse+.3*fine-.25)*2.1,0,1)
            if kind=='ground_fog':
                # Ground-relative density falls smoothly with height.
                envelope=np.exp(-(y/(.11+.045*coarse))**2)*np.clip(y*18+1,0,1)
                rho=1.15*cloud*envelope
            else:
                center=.06+.045*np.sin(6*x+a)
                envelope=np.exp(-((y-center)/.16)**2)
                rho=1.5*cloud*envelope
        elif kind=='ash_fall':
            rho=.17*grain*(.6+.4*np.sin(a+8*self.y)**2)
        elif kind=='lava_flow':
            channel=np.exp(-((x-.10*np.sin(8*self.y+self.wind))/ .13)**2)
            hot=channel*(.2+.8*grain)**2*(.7+.3*np.cos(a+12*self.y))
            rho=channel*.14
        elif kind=='fireball':
            # Purely visual expanding/fading emission, no blast parameters.
            radius=.03+.46*p
            q=np.hypot(x,y-.1*p)/radius
            envelope=np.exp(-q**4)*np.sin(np.pi*p)**2
            hot=envelope*(1-p)*(.4+.9*grain)
            rho=envelope*(.4+p)*(.4+grain)
        return np.clip(rho,0,2),np.clip(hot,0,2)

    def particles(self,p):
        kind=self.kind;age=(p-self.birth)%1
        if kind in ('rain','snow'):
            # Periodic, seeded precipitation in the existing masked layer.
            # Normalized trajectories, not weather measurements or fluid drag.
            life=(.28+.32*self.rand[:,0]) if kind=='rain' else (.52+.43*self.rand[:,0])
            idx=np.flatnonzero(age<life);s=age[idx]/life[idx];r=self.rand[idx]
            px=(r[:,1]+self.wind*s)%1
            if kind=='snow':px=(px+.045*np.sin(2*np.pi*s+r[:,4]*2*np.pi))%1
            py=-.08+1.16*s
            fade=np.minimum(np.clip(s*12,0,1),np.clip((1-s)*12,0,1))
            canvas=np.zeros((self.gh,self.gw),np.uint8)
            # Draw weaker particles first so a later dim streak cannot erase a bright one.
            for i in np.argsort(fade,kind='stable'):
                x,y,q,size=px[i],py[i],fade[i],r[i,3]
                ix,iy=round(x*(self.gw-1)),round(y*(self.gh-1))
                if kind=='rain':
                    length=3+int(size*12)
                    dx=round(self.wind*length*self.gw/max(self.gh,1)/1.16)
                    cv.line(canvas,(ix-dx,iy-length),(ix,iy),round(q*180),1,cv.LINE_AA)
                else:
                    cv.circle(canvas,(ix,iy),1+int(size*2),round(q*235),-1,cv.LINE_AA)
            return canvas.astype(np.float32)/255
        if kind not in ('volcano','ash_fall','tornado','waterspout','dust_devil','avalanche','landslide'):return np.zeros((self.gh,self.gw),np.float32)
        life=.12+.21*self.rand[:,0];s=age/life
        idx=np.flatnonzero(s<1);s=s[idx];r=self.rand[idx];theta=self.theta[idx]
        ox,oy=self.origin
        if kind=='volcano':
            px=ox+(r[:,1]-.5)*.8*s+self.wind*s*.3
            py=oy-(.32+.54*r[:,2])*4*s*(1-s)
        elif kind in ('tornado','waterspout','dust_devil'):
            z=.8*s;px=ox+self.wind*z+.12*np.sin(4*z+2*np.pi*p)*z+(.04+.18*z)*np.cos(theta+12*s)
            py=oy-z
        elif kind=='ash_fall':
            px=(r[:,1]+self.wind*s)%1;py=s
        else:
            px=ox+(r[:,1]-.5)*(.12+.46*s)+self.wind*s;py=oy+.5*s
        canvas=np.zeros((self.gh,self.gw),np.uint8)
        fade=np.sin(np.pi*s)**2
        for i in np.argsort(fade,kind='stable'):
            x,y,q,size=px[i],py[i],fade[i],r[i,3]
            if 0<=x<=1 and 0<=y<=1:
                cv.circle(canvas,(round(x*(self.gw-1)),round(y*(self.gh-1))),1+int(size*2),round(q*255),-1,cv.LINE_AA)
        return canvas.astype(np.float32)/255

    def apply(self,bgr,t,duration):
        if bgr.shape!=(*self.mask.shape,3) or bgr.dtype!=np.uint8 or not math.isfinite(t) or not math.isfinite(duration) or duration<=0:raise ValueError('invalid phenomenon target')
        p=(t%duration/duration*self.cycles)%1
        kind=self.kind
        if kind in ('rain','snow'):
            # Both fields() outputs are identically zero for precipitation.
            # Composite only nonzero density pixels with the original transfer.
            from precipitation import composite
            return composite(bgr,self.mask,self.particles(p),self.opacity,kind)
        rho,hot=self.fields(p);particles=self.particles(p)
        if kind=='volcano':hot+=particles*.8
        else:rho+=particles*.65
        if kind=='lightning':
            # Two short flashes per authored cycle, zero at the seam.
            envelope=self.light_signal(p)
            if envelope:
                ox,oy=self.origin;v=self.bolt[:,0]
                points=np.column_stack([(ox+.1*self.bolt[:,1]*np.sin(np.pi*v))*self.gw,oy*v*self.gh])
                canvas=np.zeros((self.gh,self.gw),np.uint8)
                cv.polylines(canvas,[np.rint(points).astype(np.int32)],False,255,1,cv.LINE_AA)
                hot=envelope*(canvas.astype(np.float32)/255+cv.GaussianBlur(canvas.astype(np.float32)/255,(0,0),3)*2+.07)
        rho=cv.resize(rho,(self.w,self.h))*self.mask*self.opacity
        hot=cv.resize(hot,(self.w,self.h))*self.mask*self.opacity
        smoke={'volcano':(.12,.10,.09),'ash_fall':(.22,.20,.18),'waterspout':(.52,.56,.58),'avalanche':(.77,.83,.88),'landslide':(.24,.17,.10),'dust_devil':(.38,.28,.17),'cyclone':(.65,.69,.74),'ground_fog':(.67,.73,.78),'low_cloud':(.75,.79,.84),'rain':(.65,.73,.80),'snow':(.92,.95,1.)}.get(kind,(.31,.29,.27))
        glow=(.52,.72,1.8) if kind=='lightning' else (1.9,.46,.035)
        trans=np.exp(-2*rho)[...,None]
        rgb=srgb_to_linear(bgr[...,::-1].astype(np.float32)/255)
        out=rgb*trans+np.asarray(smoke)*(1-trans)+hot[...,None]*np.asarray(glow)
        result=np.rint(np.clip(linear_to_srgb(out),0,1)*255).astype(np.uint8)[...,::-1]
        return np.where(self.mask[...,None]>0,result,bgr)
