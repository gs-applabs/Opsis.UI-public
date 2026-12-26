"""Opt-in HLL flux with exact dry-state characteristic bounds.
Uses hydrostatically reconstructed interface states from shoreline.py.
"""
import numpy as np


def flux(left,right,fl,fr,lv,rv,g,dry=1e-10):
    hl,hr=left[...,0],right[...,0]
    cl,cr=np.sqrt(g*hl),np.sqrt(g*hr)
    sl=np.minimum(lv-cl,rv-cr);sr=np.maximum(lv+cl,rv+cr)
    a,b=np.sqrt(hl),np.sqrt(hr);den=a+b
    roe=np.divide(a*lv+b*rv,den,out=np.zeros_like(lv),where=den>0)
    c=np.sqrt(.5*g*(hl+hr))
    sl=np.minimum(sl,roe-c);sr=np.maximum(sr,roe+c)
    left_dry=(hl<=dry)&(hr>dry);right_dry=(hr<=dry)&(hl>dry)
    sl=np.where(left_dry,rv-2*cr,np.where(right_dry,lv-cl,sl))
    sr=np.where(left_dry,rv+cr,np.where(right_dry,lv+2*cl,sr))
    sl=np.minimum(sl,0);sr=np.maximum(sr,0)
    den=sr-sl
    return np.divide(sr[...,None]*fl-sl[...,None]*fr+(sl*sr)[...,None]*(right-left),den[...,None],out=np.zeros_like(left),where=den[...,None]>0)
