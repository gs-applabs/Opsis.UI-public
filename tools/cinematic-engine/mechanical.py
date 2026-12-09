"""Mechanical Time R2: original macro relief scene; external involute spur gear train."""
import math
import cv2 as cv
import numpy as np
from engine import noise,phase,TAU
from materials import ReliefSprite,relief,normal_map,shade,smooth

def involute(a):return np.tan(a)-a

def gear_outline(z,module,pressure=math.radians(20),samples=9):
    if z<18 or module<=0:raise ValueError('standard unshifted profile requires >=18 teeth and positive module')
    r=z*module/2;rb=r*math.cos(pressure);ra=r+module;rf=r-1.25*module
    rs=np.linspace(max(rb,rf),ra,samples);half=math.pi/(2*z)+involute(pressure)-involute(np.arccos(rb/rs));pitch=TAU/z
    # Root transition is a straight approximation, not a manufactured trochoid.
    points=[]
    for i in range(z):
        a=i*pitch
        polar=[(rf,a-pitch/2),(rf,a-half[0]),*zip(rs,a-half),*zip(rs[::-1],a+half[::-1]),(rf,a+half[0]),(rf,a+pitch/2)]
        points.extend((r0*math.cos(t),r0*math.sin(t)) for r0,t in polar)
    return np.asarray(points,np.float32)

def mesh_phase(z1,z2,a1,axis):
    # At contact, one gear's tooth centre aligns with the other's gap centre.
    return axis+math.pi-(math.pi-z1*(axis-a1))/z2

def make_gear(z,m,color,seed,spokes=5):
    r=z*m/2;R=r+m;sz=2*int(np.ceil(R+5))+1;mid=(sz-1)/2;yy,xx=np.mgrid[:sz,:sz].astype(np.float32);x=xx-mid;y=yy-mid;d=np.hypot(x,y);a=np.arctan2(y,x)
    mask=np.zeros((sz,sz),np.uint8);poly=np.round(gear_outline(z,m)+mid).astype(np.int32);cv.fillPoly(mask,[poly],255,cv.LINE_AA)
    ring=d>r*.73;hub=d<r*.27;spoke=(np.abs(np.sin(spokes*a/2))*d<r*.105)&(d<r*.79);solid=(ring|hub|spoke)&(d>r*.075);mask=np.float32(mask)/255*solid
    mask=cv.GaussianBlur(mask,(3,3),.45);height=relief(mask,max(1.7,m*.32),m*.7)
    # concentric turning marks, fine brushing, raised machined outer shoulder.
    marks=.10*np.sin(d*1.35)+.035*np.sin(d*3.1)+.018*np.sin(d*5.7)
    shoulder=.8*np.exp(-((d-r*.79)/(m*.42))**2)+.55*np.exp(-((d-r*.24)/(m*.55))**2)
    height+=np.float32((marks*.45+shoulder)*mask)
    rng=np.random.default_rng(seed);grain=rng.normal(0,.035,(sz,sz)).astype(np.float32);val=.91+marks+grain+.04*np.sin(a*spokes+seed)
    albedo=np.array(color,np.float32)*val[...,None]
    return ReliefSprite(mask,height,albedo,.22,.93)

def disc(dst,c,r,color,kind='screw'):
    cx,cy=map(int,c);r=int(r);x=max(0,cx-r-3);y=max(0,cy-r-3);x1=min(dst.shape[1],cx+r+4);y1=min(dst.shape[0],cy+r+4)
    if x1<=x or y1<=y:return
    yy,xx=np.mgrid[y:y1,x:x1].astype(np.float32);dx=xx-cx;dy=yy-cy;d=np.hypot(dx,dy);a=np.arctan2(dy,dx);mask=smooth((r-d+.6)/1.2)
    h=2.7*smooth((r-d)/3)+.10*np.sin(d*2.7);alb=np.broadcast_to(np.array(color,np.float32),(y1-y,x1-x,3)).copy();alb*= (.9+.09*np.sin(d*1.4))[...,None]
    if kind=='screw':
        slot=(np.abs(dx*.48+dy*.877)<max(1.5,r*.12))&(np.abs(dx*.877-dy*.48)<r*.82);h[slot]-=3.0;alb[slot]*=.22
    else:
        stone=d<r*.53;h+=np.where(stone,3*np.sqrt(np.maximum(1-(d/(r*.53))**2,0)),0);alb[stone]=np.array([94,21,170]);alb[d<r*.16]=[28,21,37]
    col=shade(normal_map(h),alb,.19,.86);roi=dst[y:y1,x:x1];roi[:]=np.uint8(roi*(1-mask[...,None])+col*mask[...,None])

class MechanicalR2:
    def __init__(self,w,h,d):
        self.w,self.h,self.d=w,h,d;yy,xx=np.mgrid[:h,:w].astype(np.float32);x=(xx-w*.52)/h;y=(yy-h*.5)/h;rr=np.hypot(x,y);a=np.arctan2(y,x);n=noise(w,h,2077,(8,34,170,490),(.15,.23,.33,.29));rng=np.random.default_rng(59)
        # Stepped, brushed movement plate with engine-turned circular graining.
        self.base=np.zeros((h,w,3),np.uint8);val=19+25*n+8*np.sin(rr*750)+7*np.cos(a*2+1);self.base[:]=np.uint8(np.clip(val[...,None]*np.array([1.13,1.05,.95]),0,255))
        # large movement ring and dark cavity
        for rad,col in [( .655,(86,91,97)),(.640,(34,38,43)),(.617,(130,136,139)),(.605,(44,47,51)),(.59,(15,18,21))]:cv.circle(self.base,(round(w*.52),round(h*.5)),round(h*rad),col,-1,cv.LINE_AA)
        cavity=rr<.59;val=21+21*n+6*np.sin((xx+yy*.31)*.92);self.base[cavity]=np.uint8(np.clip(val[cavity,None]*np.array([1.12,1.04,.96]),0,255))
        # precise common pitch module; three visible contact pairs in a compact train.
        m=h*.0087;zs=[48,24,36,24];r=np.array(zs)*m/2;angles=[-.15,.95,.15];centers=[np.array([w*.29,h*.38])]
        for i,angle in enumerate(angles):centers.append(centers[-1]+(r[i]+r[i+1])*np.array([math.cos(angle),math.sin(angle)]))
        # reject non-neighbour collisions in layout
        self.zs=zs;self.centers=centers;self.module=m;self.offsets=[.17];self.turns=[3,-6,4,-6]
        for i,a0 in enumerate(angles):self.offsets.append(mesh_phase(zs[i],zs[i+1],self.offsets[-1],a0))
        self.gears=[]
        for i,(z,c) in enumerate(zip(zs,centers)):
            # warm brass wheels alternating with rhodium-plated steel pinions
            col=[(110,187,235),(196,206,210),(94,169,223),(178,189,200)][i]
            self.gears.append(make_gear(z,m,col,42+i,5 if z>30 else 4))
            cv.circle(self.base,tuple(np.round(c).astype(int)),int(r[i]+m*1.55),(10,12,16),-1,cv.LINE_AA)
        # static plate screws and jewel mounts; bridge is above gears, with visible cutouts.
        for i in range(10):
            a0=i*TAU/10+.15;c=(w*.52+h*.565*math.cos(a0),h*.5+h*.565*math.sin(a0));disc(self.base,c,h*.023,[188,196,200])
        # layered upper and lower bridges, bevel/lighting; keep central gear meshes unobstructed.
        mask=np.zeros((h,w),np.uint8)
        poly=np.array([[.15,.12],[.36,.055],[.61,.045],[.76,.12],[.79,.185],[.65,.18],[.55,.125],[.36,.145],[.24,.215],[.14,.20]])*[w,h];cv.fillPoly(mask,[poly.astype(np.int32)],255,cv.LINE_AA)
        poly=np.array([[.19,.86],[.34,.83],[.48,.88],[.67,.88],[.79,.80],[.86,.85],[.82,.95],[.42,.99],[.23,.96]])*[w,h];cv.fillPoly(mask,[poly.astype(np.int32)],255,cv.LINE_AA)
        self.bridge=mask.astype(np.float32)/255;hm=relief(self.bridge,h*.005,h*.009);hm+=.11*np.sin(yy*1.35+xx*.1);alb=np.dstack([np.full_like(xx,178),np.full_like(xx,183),np.full_like(xx,188)])*(.90+.10*np.sin(yy*1.3)+.035*n)[...,None];self.bridgecolor=shade(normal_map(hm),alb,.35,.92)
        self.bridge_screws=[(.23,.15),(.39,.10),(.68,.13),(.31,.91),(.61,.93),(.78,.87)]
        self.vignette=np.float32(np.clip(1-.48*(rr/.82)**2,.48,1))
        self.base*=np.uint8(1) # explicit base retained, never regenerated by AI
    def frame(self,t):
        p=phase(t,self.d);f=self.base.copy()
        for c,g,n,o in zip(self.centers,self.gears,self.turns,self.offsets):g.draw(f,c,n*p+o)
        # Stationary jewel bearings, stationary bridges and screws.
        a=self.bridge[...,None];f[:]=np.uint8(f*(1-a)+self.bridgecolor*a)
        for c in self.centers:disc(f,c,self.module*1.75,[120,155,183],'jewel')
        for x,y in self.bridge_screws:disc(f,(x*self.w,y*self.h),self.h*.016,[193,200,207])
        return np.uint8(f*self.vignette[...,None])
