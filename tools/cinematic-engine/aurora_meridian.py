"""Original periodic procedural night landscape; no external assets or AI frames.
Review output only. Native raster at FHD or UHD, bounded 30-second/60fps clock.
"""
import math
import numpy as np
import cv2 as cv

PROFILES=((1920,1080),(3840,2160),(640,360))
FPS=60
SECONDS=30
FRAMES=FPS*SECONDS


def phase(frame):
    if type(frame) is not int or not 0<=frame<=FRAMES:raise ValueError('frame outside loop')
    return math.tau*(frame%FRAMES)/FRAMES


class AuroraMeridian:
    def __init__(self,width=1920,height=1080):
        if (width,height) not in PROFILES:raise ValueError('unsupported raster profile')
        self.w,self.h=width,height;self.shore=int(.685*height);self.wh=height-self.shore
        w,h=width,self.shore;scale=height/1080;pad=math.ceil(150*scale);self.pad=pad
        rng=np.random.default_rng(12304)
        x=np.linspace(0,1,w,dtype=np.float32)[None,:];y=np.linspace(0,h/height,h,dtype=np.float32)[:,None]
        # BGR, blue-black zenith, warmer low horizon. Subtle 2D atmosphere.
        haze=np.exp(-((y-.64)/.21)**2)
        glow=np.exp(-((x-.68)/.34)**2-((y-.52)/.36)**2)
        sky=np.empty((h,w,3),np.uint8)
        for c,(base,hor,g) in enumerate(((24,37,11),(12,23,11),(10,21,5))):
            sky[...,c]=np.clip(base+hor*haze+g*glow,0,255)
        # Fixed seeded star field, small PSF with a sparse set of bright stars.
        stars=np.zeros_like(sky)
        for _ in range(510):
            sx=int(rng.integers(0,w));sy=int(rng.integers(0,int(h*.78)))
            value=int(rng.integers(16,123));r=max(1,round(scale))
            cv.circle(stars,(sx,sy),r,(value,min(255,value+5),min(255,value+12)),-1,cv.LINE_AA)
        stars=cv.GaussianBlur(stars,(0,0),max(.4,.55*scale));sky=cv.add(sky,stars)
        # Crescent moon; separate bloom layer, then disk and offset shadow.
        mx,my=int(.80*w),int(.15*height);r=max(5,int(25*scale))
        bloom=np.zeros_like(sky);cv.circle(bloom,(mx,my),r,(78,65,41),-1,cv.LINE_AA)
        sky=cv.add(sky,cv.GaussianBlur(bloom,(0,0),max(2,12*scale)))
        moon=np.zeros((h,w),np.uint8);cv.circle(moon,(mx,my),r,255,-1,cv.LINE_AA)
        cv.circle(moon,(mx-int(.38*r),my-int(.18*r)),r,0,-1,cv.LINE_AA)
        sky[moon>0]=[196,218,237]
        self.sky=sky
        # Three layered mountain ridges, distinct silhouettes and fine deterministic relief.
        self.land=np.zeros_like(sky);self.landmask=np.zeros((h,w),np.uint8)
        xx=np.linspace(0,1,w)
        for layer,(level,amp,color) in enumerate(((.545,.043,(56,43,35)),(.601,.057,(39,29,25)),(.651,.031,(22,18,16)))):
            profile=level+amp*(.58*np.sin(xx*math.tau*(2.2+layer*.45)+layer*2.2)+.32*np.sin(xx*math.tau*(5.1+layer)+1.4)+.14*np.sin(xx*math.tau*(17+layer*7)+3))
            profile+=.0035*np.sin(xx*math.tau*49+layer)*np.sin(xx*math.tau*7)
            ridge=np.clip(np.rint(profile*height),0,h-1).astype(np.int32)
            mask=np.arange(h)[:,None]>=ridge[None,:]
            depth=np.clip((np.arange(h)[:,None]-ridge[None,:])/(height*.15),0,1)
            shade=(1-.36*depth)
            for c,val in enumerate(color):self.land[...,c][mask]=(val*shade[mask]).astype(np.uint8)
            self.landmask[mask]=255
        # Two broad aurora ribbons, native raster, with light filaments and taper.
        ax=np.linspace(-pad/w,1+pad/w,w+2*pad,dtype=np.float32)[None,:]
        yy=np.arange(h,dtype=np.float32)[:,None]/height
        self.ribbons=[];self.reflections=[]
        for i in range(2):
            path=(.28+i*.08+.07*np.sin(ax*math.tau*1.05+i*1.5)+.028*np.sin(ax*math.tau*2.8+1.6+i))
            offset=yy-path
            curtain=np.exp(-(offset/(.060+i*.018))**2)*(.66+.24*np.sin(ax*math.tau*7.2+i)+.10*np.sin(ax*math.tau*37+i))
            filaments=(.64+.36*np.sin(ax*math.tau*62+2*np.sin(ax*math.tau*9)+offset*11+i)**2)
            edge=np.exp(-((offset-.045)/.019)**2)*.46
            fade=np.exp(-((ax-(.45+i*.08))/.50)**4)
            strength=np.clip((curtain*filaments+edge)*fade,0,1)
            plate=np.empty((h,w+2*pad,3),np.uint8)
            for c,val in enumerate(((48,101,21),(76,37,74))[i]):plate[...,c]=np.clip(strength*val,0,255).astype(np.uint8)
            self.ribbons.append(plate)
            reflected=cv.resize(plate[::-1],(w+2*pad,self.wh),interpolation=cv.INTER_LINEAR)
            attenuation=np.linspace(.52,.09,self.wh,dtype=np.float32)[:,None,None]
            self.reflections.append((reflected*attenuation).astype(np.uint8))
        # Calm lake, horizon haze, deterministic short ripples.
        wy=np.linspace(0,1,self.wh,dtype=np.float32)[:,None];wx=x
        lake=np.empty((self.wh,w,3),np.uint8)
        ripples=2.2*np.sin(wy*math.tau*44+np.sin(wx*math.tau*4))*np.sin(wx*math.tau*19+wy*8)
        for c,(b,a) in enumerate(((15,23),(9,14),(7,10))):lake[...,c]=np.clip(b+a*(1-wy)**1.5+ripples,0,255)
        self.lake=lake
        self.water_x,self.water_y=np.meshgrid(np.arange(w,dtype=np.float32),np.arange(self.wh,dtype=np.float32))
        self.shoreline=np.zeros((max(2,round(3*scale)),w,3),np.uint8);self.shoreline[:]=[35,29,24]

    def frame(self,index):
        p=phase(index);w=self.w;pad=self.pad
        # Fractional translations are calculated from periodic phase, not interpolated video frames.
        a=pad*.72*math.sin(p);b=pad*.62*math.sin(p+1.9)
        gain1=.79+.16*math.cos(p+.5);gain2=.70+.20*math.sin(p+1.2)
        def shifted(plate,offset):
            k=math.floor(offset);fraction=offset-k;left=pad+k
            return cv.addWeighted(plate[:,left:left+w],1-fraction,plate[:,left+1:left+1+w],fraction,0)
        sky=cv.addWeighted(shifted(self.ribbons[0],a),gain1,shifted(self.ribbons[1],b),gain2,0)
        sky=cv.add(self.sky,sky);cv.copyTo(self.land,self.landmask,sky)
        # Mirrored, gently moving light; smooth row-dependent distortion without wrap.
        water=cv.addWeighted(shifted(self.reflections[0],a),gain1,shifted(self.reflections[1],b),gain2,0)
        delta=(4*self.h/1080*np.sin(np.arange(self.wh,dtype=np.float32)*.14+p*2))[:,None]
        water=cv.remap(water,self.water_x+delta,self.water_y,cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE)
        water=cv.add(self.lake,water)
        water[:len(self.shoreline)]=self.shoreline
        return np.concatenate((sky,water),axis=0)
