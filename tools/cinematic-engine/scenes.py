"""Original procedural concept scenes; not captured photographs."""
import numpy as np, cv2 as cv, math
from engine import noise, phase, ease, TAU
class Saturn:
    def __init__(self,w,h,d):
        self.w,self.h,self.d=w,h,d; rng=np.random.default_rng(411)
        yy,xx=np.mgrid[:h,:w].astype(np.float32);x=(xx-w*.52)/h;y=(yy-h*.39)/h
        sky=np.zeros((h,w,3),np.float32);v=noise(w,h,91,(5,17,45,160),(.5,.3,.15,.05));sky[:]=[12,8,7];sky+=v[...,None]*np.array([9,7,5]);sky=np.uint8(sky)
        for _ in range(2200):
            a=int(rng.integers(w));b=int(rng.integers(h*.85));l=int(rng.integers(30,145));cv.circle(sky,(a,b),0,(l,min(255,l+3),min(255,l+9)),-1)
        r=.25; ang=-.23;u=x*np.cos(ang)+y*np.sin(ang);vv=-x*np.sin(ang)+y*np.cos(ang);rr=np.sqrt(u*u+(vv/.32)**2); disk=x*x+y*y<=r*r
        z=np.sqrt(np.maximum(r*r-x*x-y*y,0))/r;nx=x/r;ny=y/r
        light=np.clip(-.64*nx-.36*ny+.68*z,0,1);shade=.10+.90*light**.8
        # gas bands and fine differential streaks
        lat=(ny*.94+nx*.17+z*.10);band=.5+.16*np.sin(lat*45)+.08*np.sin(lat*103)+.05*np.sin(lat*218)+.08*np.sin(lat*15)
        band+=.10*(v-.5);base=np.stack([100+45*band,137+58*band,168+67*band],-1)*shade[...,None]
        planet=np.uint8(np.clip(base,0,255));
        ring=(rr>r*1.22)&(rr<r*2.35);q=rr/r
        bands=.64+.13*np.sin(q*155)+.07*np.sin(q*410)+.10*np.sin(q*37)+.07*np.sin(q*930)
        bands*=1-.88*np.exp(-((q-1.95)/.033)**2);bands*=1-.43*np.exp(-((q-2.27)/.012)**2)
        bands*=ease((q-1.22)/.14)*ease((2.35-q)/.025)
        ringlight=np.stack([128*bands,164*bands,194*bands],-1);# Ray/sphere shadow: ring points in inclined plane, same sun direction as disk.
        rz=-vv*np.sqrt(1-.32**2)/.32; dot=x*(-.64)+y*(-.36)+rz*.68; dist=np.sqrt(np.maximum(x*x+y*y+rz*rz-dot*dot,0));shadow=(dot<0)*ease((r-dist)/.012);ringlight*=1-.88*shadow[...,None]
        self.base=sky.copy();back=ring&((vv<0)|~disk);self.base[back]=np.uint8(np.clip(ringlight[back],0,255));self.base[disk]=planet[disk];front=ring&(vv>=0);self.base[front]=np.uint8(np.clip(ringlight[front],0,255))
        # camera stands on an icy moon. Layered heightfield and grain, fixed horizon.
        terrain=noise(w,h,18,(9,30,95,280,700),(.37,.27,.19,.12,.05));ridge=(h*(.82+.025*np.sin(xx[0]/w*9)+.013*np.sin(xx[0]/w*37)+.015*np.sin(xx[0]/w*17)))
        ground=yy>=ridge[None,:];dy=np.clip((yy-ridge[None,:])/h/.2,0,1); texture=(.3+.7*terrain)*(.60+.40*dy); edge=cv.Laplacian(terrain,cv.CV_32F);texture=np.clip(texture+edge*1.7,0,1)
        g=np.stack([22+100*texture,18+84*texture,14+70*texture],-1);self.base[ground]=np.uint8(g[ground]);
        # localized atmospheric band movement on visible disk only, never on rings.
        y0=max(0,int(h*.39-r*h));y1=min(h,int(h*.39+r*h)+1);x0=max(0,int(w*.52-r*h));x1=min(w,int(w*.52+r*h)+1);self.roi=(x0,y0,x1,y1)
        sl=np.s_[y0:y1,x0:x1];self.a=(disk&~front)[sl].astype(np.float32)*shade[sl];self.lat=lat[sl];self.lon=np.arctan2(nx[sl],z[sl]);self.tw=rng.integers(0,w,70);self.ty=rng.integers(0,int(h*.75),70);self.twphase=rng.uniform(0,TAU,70)
        self.planetmask=(disk|ring)
    def frame(self,t):
        p=phase(t,self.d);f=self.base.copy();x,y,x1,y1=self.roi
        # Zonal circulation: subtle periodic transport of storm texture, not a spin of the rings.
        wave=(np.sin(self.lon*9+p*2+self.lat*21)+.5*np.sin(self.lon*17-p+self.lat*30))*self.a*5.2
        f[y:y1,x:x1]=np.uint8(np.clip(f[y:y1,x:x1].astype(np.float32)+wave[...,None]*np.array([.7,.9,1.]),0,255))
        mx=int(self.w*(.52+.39*np.cos(p)));my=int(self.h*(.39+.22*np.sin(p)))
        mr=max(3,int(self.h*.008));yy,xx=np.mgrid[-mr:mr+1,-mr:mr+1];m=xx*xx+yy*yy<=mr*mr
        lit=.15+.85*np.clip((-.5*xx-.3*yy+.81*np.sqrt(np.maximum(mr*mr-xx*xx-yy*yy,0)))/mr,0,1)
        sl=np.s_[my-mr:my+mr+1,mx-mr:mx+mr+1];v=m&~self.planetmask[sl];f[sl][v]=np.stack([lit*130,lit*145,lit*155],-1)[v].astype(np.uint8)
        return f
class Aurora:
    def __init__(self,w,h,d):
        self.w,self.h,self.d=w,h,d;rng=np.random.default_rng(88);yy,xx=np.mgrid[:h,:w].astype(np.float32);x=xx/w;y=yy/h
        n=noise(w,h,90,(7,21,80,220),(.5,.25,.17,.08));glow=np.exp(-((y-.55)/.30)**2);sky=np.stack([12+26*glow+9*n,7+14*glow+7*n,4+9*glow+5*n],-1);sky=np.uint8(sky)
        for _ in range(1800):
            a=int(rng.integers(w));b=int(rng.integers(h*.62));l=int(rng.integers(40,190));cv.circle(sky,(a,b),0,(l,min(255,l+2),min(255,l+6)),-1)
        self.base=sky.copy();self.hor=int(h*.70);self.mountmask=np.zeros((h,w),bool)
        for j in range(3):
            seed=32+j;rg=np.random.default_rng(seed);xp=np.linspace(0,1,18+j*8);yp=rg.uniform(.43+j*.055,.64+j*.018,len(xp)); ridge=np.interp(np.linspace(0,1,w),xp,yp)+.006*np.sin(np.arange(w)*.071)+.003*np.sin(np.arange(w)*.24)
            mask=(y>=ridge[None,:])&(yy<self.hor);dist=y-ridge[None,:];tex=noise(w,h,seed,(9,32,105,390),(.36,.3,.22,.12));slope=cv.Laplacian(tex,cv.CV_32F);snow=(1-ease((dist-.03)/.1))*(.30+.7*ease((tex-.40)/.2));val=np.clip(11+18*tex+80*snow+12*slope,0,120);c=np.stack([val*1.12,val*.96,val*.82],-1).astype(np.uint8);self.base[mask]=c[mask];self.mountmask|=mask
        # stars & mountains are fixed; only emitted aurora and lake reflection change.
        self.skyh=int(h*.67);sw=w//3;sh=self.skyh//3;self.x,self.y=np.meshgrid(np.linspace(0,1,sw,dtype=np.float32),np.linspace(0,.67,sh,dtype=np.float32));self.noise=noise(sw,sh,119,(9,24,70,155),(.35,.25,.25,.15));self.visible=(~self.mountmask[:self.skyh]).astype(np.float32);self.rip=noise(w,h-self.hor,95,(15,55,120,400),(.1,.2,.3,.4));self.water_y,self.water_x=np.mgrid[:h-self.hor,:w].astype(np.float32)
        refl=self.base[self.hor-1::-1][:h-self.hor];self.base[self.hor:]=np.uint8(refl*.45+np.array([9,6,5]));
    def frame(self,t):
        p=phase(t,self.d);x,y=self.x,self.y;light=np.zeros((*x.shape,3),np.float32)
        for k in range(3):
            center=.27+k*.073+.035*np.sin(x*8+p*(1 if k!=1 else -1)+k)+.023*np.sin(x*19+p+k*1.8);dy=y-center
            curtain=np.exp(-np.maximum(dy,0)**2/.00013)*np.exp(-np.maximum(-dy,0)**2/(.006+k*.0015));stri=.42+.35*np.sin(x*90+2*np.sin(x*20+p)+p+k)**2+.23*self.noise
            taper=ease(x/.12)*ease((1-x)/.13);val=curtain*stri*taper*(.78+.22*np.sin(p+k));col=np.array([68+30*k,150-20*k,12+18*k]);light+=val[...,None]*col
            top=np.exp(-((dy+.065)/.045)**2)*stri*taper*.25;light+=top[...,None]*np.array([95,13,105])
        aur=cv.resize(light,(self.w,self.skyh),interpolation=cv.INTER_LINEAR)*self.visible[...,None];f=self.base.copy();f[:self.skyh]=np.uint8(np.clip(f[:self.skyh].astype(np.float32)+aur,0,255))
        # Reflection sampled by depth with wind waves, exclusively below shoreline.
        wh=self.h-self.hor;ref=np.zeros((wh,self.w,3),np.float32);top=min(wh,self.hor-self.skyh);take=wh-top;ref[top:]=aur[::-1][:take];dx=(3+16*self.water_y/wh)*np.sin(self.water_y*.18+self.water_x*.009+p*3);remap=cv.remap(ref,(self.water_x+dx).astype(np.float32),self.water_y,cv.INTER_LINEAR,borderMode=cv.BORDER_REFLECT101)
        wave=(.62+.26*np.sin(self.water_y*.26+p*4+self.rip*7))*(.55-.22*self.water_y/wh);f[self.hor:]=np.uint8(np.clip(f[self.hor:].astype(np.float32)+remap*wave[...,None],0,255));return f
SCENES={'11-saturn-beyond-the-rings':Saturn,'03-aurora-borealis':Aurora}

class Mechanical:
    """Macro-style skeleton gear mechanism, analytic gear train ratios."""
    def __init__(self,w,h,d):
        self.w,self.h,self.d=w,h,d;yy,xx=np.mgrid[:h,:w].astype(np.float32);x=(xx-w*.52)/h;y=(yy-h*.5)/h;rr=np.hypot(x,y);tex=noise(w,h,219,(8,35,180,620),(.22,.26,.30,.22));v=np.clip(22+25*tex+7*np.sin(rr*1250)+45*np.exp(-((rr-.46)/.055)**2),0,100);self.base=np.stack([v*1.04,v*.99,v*.91],-1).astype(np.uint8)
        center=(int(w*.52),int(h*.50));
        for r in (.47,.49,.51,.525):cv.circle(self.base,center,int(h*r),(64,64,61),max(1,int(h*.001)),cv.LINE_AA)
        # machined support plate and recessed, slotted screws
        for i in range(12):
            a=i*TAU/12;cx=round(center[0]+h*.485*np.cos(a));cy=round(center[1]+h*.485*np.sin(a));r=round(h*.017);cv.circle(self.base,(cx,cy),r+4,(7,8,9),-1,cv.LINE_AA);cv.circle(self.base,(cx,cy),r,(110,113,116),-1,cv.LINE_AA);cv.ellipse(self.base,(cx,cy),(r-2,r-2),-25,190,340,(183,183,181),2,cv.LINE_AA);cv.line(self.base,(round(cx-r*.73*np.cos(a)),round(cy-r*.73*np.sin(a))),(round(cx+r*.73*np.cos(a)),round(cy+r*.73*np.sin(a))),(20,21,23),max(2,r//4),cv.LINE_AA)
        # pitch radius proportional to tooth count, center distances are sums of pitch radii
        k=h*.00365;z1,z2,z3=48,24,36;r1,r2,r3=k*z1,k*z2,k*z3; a=.22;b=-.83;c1=np.array([w*.36,h*.51]);c2=c1+(r1+r2)*np.array([np.cos(a),np.sin(a)]);c3=c2+(r2+r3)*np.array([np.cos(b),np.sin(b)]);self.gears=[]
        for c,r,z,col,rev,ph in [(c1,r1,z1,(75,153,220),3,0),(c2,r2,z2,(140,165,180),-6,0.065),(c3,r3,z3,(76,148,207),4,0.03)]:
            g=self.make_gear(r,z,col);self.gears.append((tuple(c),g,rev,ph))
            # static dark bearing / contact shadow; all rotating parts separate
            cv.circle(self.base,tuple(np.round(c).astype(int)),int(r*1.09),(10,12,15),-1,cv.LINE_AA)
        self.glow=np.clip(1-rr/.85,.30,1)**.7;self.base=np.uint8(self.base*self.glow[...,None]);
    @staticmethod
    def make_gear(radius,n,color):
        r=float(radius);size=int(2*r*1.15)+8;yy,xx=np.mgrid[:size,:size].astype(np.float32);x=(xx-(size-1)/2);y=(yy-(size-1)/2);d=np.hypot(x,y);a=np.arctan2(y,x)
        u=(a/TAU*n+.5)%1;tooth=np.interp(u,[0,.15,.28,.72,.85,1],[.955,.955,1.055,1.055,.955,.955]);outer=r*tooth
        outer_alpha=ease((outer-d+.65)/1.3);inner=ease((d-r*.68+.65)/1.3);hub=ease((r*.23-d+.65)/1.3);spokes=np.maximum(0,np.cos(a*6));spokes=ease((spokes-.75)/.14)*ease((r*.72-d)/2);alpha=outer_alpha*np.maximum.reduce([inner,hub,spokes]);
        light=.79+.23*np.cos(a+.8)+.085*np.sin(d*1.7)+.035*np.sin(d*4.3);bevel=np.exp(-((outer-d)/2.3)**2)*(.45+.45*np.cos(a+.7));innerbev=np.exp(-((d-r*.68)/2)**2)*inner*.25;value=np.clip(light+bevel+innerbev,0,1.6);rgb=np.clip(np.array(color)*value[...,None],0,255); # center jewel, layered bushing
        jewel=d<r*.08;rgb[jewel]=np.stack([80+80*np.cos(a),35+30*np.cos(a),105+90*np.cos(a)],-1)[jewel];
        return np.dstack([rgb,np.uint8(alpha*255)]).astype(np.uint8)
    def frame(self,t):
        p=phase(t,self.d);f=self.base.copy()
        from engine import sprite
        for c,g,n,ph in self.gears:sprite(f,g,c,1,-(p*n+ph)*180/math.pi)
        # keep shafts stationary on top of rotating gears
        for c,g,_,_ in self.gears:
            c=tuple(np.round(c).astype(int));r=max(4,g.shape[0]//40);cv.circle(f,c,r+2,(34,38,43),-1,cv.LINE_AA);cv.circle(f,c,r,(128,133,137),-1,cv.LINE_AA);cv.line(f,(c[0]-r+1,c[1]+1),(c[0]+r-1,c[1]-1),(34,36,40),2,cv.LINE_AA)
        return f
SCENES['14-mechanical-time']=Mechanical

# Rejected concepts are retained for history but not part of active render queue.
from mechanical import MechanicalR2
SCENES={'14-mechanical-time-r2':MechanicalR2}
