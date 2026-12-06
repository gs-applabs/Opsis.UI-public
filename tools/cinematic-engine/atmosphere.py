"""Loopable procedural atmospheric compositing. Not a CFD solver.
Analytic periodic waves and advected density fields, explicit author masks.
"""
import numpy as np
import cv2 as cv
from engine import noise, phase, alpha_over
from pbr_scene import srgb_to_linear,linear_to_srgb

class Atmosphere:
    def __init__(self,w,h,kind,seed=1,cycles=2,opacity=.65):
        if kind not in ('smoke','fire','water_surface') or cycles<1 or int(cycles)!=cycles or not 0<=opacity<=1:raise ValueError('invalid effect')
        self.w,self.h,self.kind,self.cycles,self.opacity=w,h,kind,int(cycles),opacity
        self.y,self.x=np.mgrid[:h,:w].astype(np.float32);self.x/=max(w,1);self.y/=max(h,1)
        self.n=noise(w,h,seed).astype(np.float32);self.n2=noise(w,h,seed+21).astype(np.float32)
    def fields(self,t,duration):
        a=phase(t,duration)*self.cycles;x,y=self.x,self.y
        if self.kind=='water_surface':
            v=2*np.pi;f=v*(3*x+8*y)+a;g=v*(7*x-4*y)-2*a
            dx=.8*np.cos(f)+.38*np.cos(g);dy=1.5*np.cos(f)-.35*np.cos(g)
            return dx.astype(np.float32),dy.astype(np.float32)
        # Periodic upward advection with wrap; mask and plume envelope contain the effect.
        mx=((x+.055*np.sin(10*y+a)+.03*np.sin(a))*self.w).astype(np.float32)
        my=((y+a/(2*np.pi))*self.h).astype(np.float32)
        n=cv.remap(self.n,mx,my,cv.INTER_LINEAR,borderMode=cv.BORDER_WRAP)
        n2=cv.remap(self.n2,mx*.8,my,cv.INTER_LINEAR,borderMode=cv.BORDER_WRAP)
        width=.09+.24*(1-y);center=.5+.12*(1-y)*np.sin(5*y+a)
        envelope=np.exp(-((x-center)/width)**2)*np.clip(y*3,0,1)*np.clip((1-y)*25,0,1)
        density=np.clip((.65*n+.35*n2-.28)*2.1,0,1)*envelope
        return density.astype(np.float32),n
    def apply(self,bgr,mask,t,duration):
        if bgr.shape!=(self.h,self.w,3) or mask.shape!=(self.h,self.w) or not np.isfinite(mask).all() or np.any((mask<0)|(mask>1)):raise ValueError('invalid effect target/mask')
        a,b=self.fields(t,duration)
        if self.kind=='water_surface':
            xx=self.x*self.w;yy=self.y*self.h
            remap=cv.remap(bgr,xx+2.6*a,yy+1.6*b,cv.INTER_LINEAR,borderMode=cv.BORDER_REFLECT101)
            # Moving normal-derived glints, deliberately restrained.
            glint=np.maximum(0,(1-.10*(a+.2)**2-.22*(b-.8)**2))**12
            target=np.clip(remap.astype(float)+glint[...,None]*np.array([12,10,7]),0,255)
            return alpha_over(bgr,target,mask*self.opacity)
        density=a*mask*self.opacity
        src=srgb_to_linear(bgr.astype(float)/255)
        if self.kind=='smoke':
            trans=np.exp(-2.2*density)[...,None];result=src*trans+np.array([.26,.24,.22])*(1-trans)
        else:
            temp=np.clip(b*1.6-.25,0,1);radiance=np.stack([.04*temp**2,.12+.7*temp**3,.5+2*temp],-1)
            result=src*np.exp(-density[...,None]*.5)+radiance*density[...,None]
        out=np.uint8(np.clip(linear_to_srgb(result),0,1)*255+.5)
        return np.where(mask[...,None]>0,out,bgr)
