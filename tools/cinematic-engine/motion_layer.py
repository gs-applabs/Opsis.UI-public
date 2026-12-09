"""Recipe adapter for bounded periodic photographic motion with fixed anchors."""
import math
import cv2 as cv
import numpy as np
from motion_fields import MotionField

class MotionLayer:
    def __init__(self, plate, mask, *, flow_top, flow_bottom=None, cycles=1, second_half_scale=1.0):
        if plate.dtype!=np.uint8 or plate.ndim!=3 or plate.shape[2]!=3:raise ValueError('BGR8 required')
        h,w=plate.shape[:2]
        if not 1<=w<=3840 or not 1<=h<=2160 or mask.shape!=(h,w):raise ValueError('invalid dimensions')
        if not np.isfinite(mask).all() or np.any((mask<0)|(mask>1)):raise ValueError('invalid mask')
        if type(cycles) is not int or not 1<=cycles<=30:raise ValueError('invalid cycles')
        def vector(v):
            if not isinstance(v,(list,tuple)) or len(v)!=2 or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>.06 for x in v):raise ValueError('flow fractions must be -0.06..0.06')
            return np.array(v,np.float32)*np.array([w,h],np.float32)
        top=vector(flow_top);bottom=top if flow_bottom is None else vector(flow_bottom)
        x,y,bw,bh=cv.boundingRect(np.uint8(mask>0))
        if not bw or not bh:raise ValueError('empty motion mask')
        pad=int(np.ceil(max(np.max(np.abs(top)),np.max(np.abs(bottom)))/2))+2
        l,t=max(0,x-pad),max(0,y-pad);r,b=min(w,x+bw+pad),min(h,y+bh+pad)
        self.roi=(l,t,r,b);self.shape=plate.shape;self.cycles=cycles
        v=np.linspace(0,1,b-t,dtype=np.float32)[:,None,None]
        flow=np.broadcast_to(top[None,None,:]*(1-v)+bottom[None,None,:]*v,(b-t,r-l,2)).copy()
        self.field=MotionField(plate[t:b,l:r],mask[t:b,l:r],flow,3600,second_half_scale)
        self.active=self.field.mask>0
    def apply(self,frame,t,duration):
        if frame.shape!=self.shape or frame.dtype!=np.uint8:raise ValueError('invalid target')
        if not math.isfinite(t) or not math.isfinite(duration) or duration<=0:raise ValueError('invalid time')
        l,top,r,b=self.roi
        result=self.field.sample(((t%duration)/duration*self.cycles)%1.0)
        np.copyto(frame[top:b,l:r],result,where=self.active[...,None])
