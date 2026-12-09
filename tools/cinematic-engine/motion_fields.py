"""Original periodic masked photo advection, no learned model or external service."""
import math
import cv2 as cv
import numpy as np

class MotionField:
    def __init__(self, plate, mask, flow, frames, second_half_scale=1.0):
        if plate.dtype!=np.uint8 or plate.ndim!=3 or plate.shape[2]!=3:raise ValueError('BGR8 required')
        if mask.shape!=plate.shape[:2] or flow.shape!=(*mask.shape,2):raise ValueError('shape mismatch')
        if not np.isfinite(mask).all() or not np.isfinite(flow).all() or np.any((mask<0)|(mask>1)) or np.max(np.abs(flow))>256:raise ValueError('invalid mask/flow')
        if type(frames) is not int or not 2<=frames<=3600:raise ValueError('frame count')
        if type(second_half_scale) not in (int,float) or not math.isfinite(second_half_scale) or not 0<second_half_scale<=1:raise ValueError('second_half_scale must be in (0,1]')
        self.second_half_scale=float(second_half_scale)
        self.plate=plate.copy();self.frames=frames
        self.mask=mask.astype(np.float32).copy();self.flow=flow.astype(np.float32).copy()
        self.x,self.y=np.meshgrid(np.arange(mask.shape[1],dtype=np.float32),np.arange(mask.shape[0],dtype=np.float32))
        self.base=self.plate.astype(np.float32)
    def frame(self,index):
        if type(index) is not int or not 0<=index<=self.frames:raise ValueError('invalid frame index')
        return self.sample((index%self.frames)/self.frames)
    def sample(self,p):
        if not isinstance(p,(int,float)) or not math.isfinite(p):raise ValueError('invalid phase')
        p=p%1.0
        # Both seams (p=0 and p=.5) show zero displacement, so scaling the displacement of the second half-cycle keeps the loop seamless
        # while making content period one full cycle. second_half_scale=1.0 is the legacy two-phase behaviour (repeats every half cycle).
        gain=1.0 if p<.5 else self.second_half_scale
        def warp(q):
            x=self.x-(q-.5)*gain*self.flow[...,0];y=self.y-(q-.5)*gain*self.flow[...,1]
            a=cv.remap(self.plate,x,y,cv.INTER_LINEAR,borderMode=cv.BORDER_REFLECT_101).astype(np.float32)
            coverage=cv.remap(self.mask,x,y,cv.INTER_LINEAR,borderMode=cv.BORDER_CONSTANT)
            return self.base+(a-self.base)*coverage[...,None]
        w=math.sin(math.pi*p)**2
        a=warp(p)*w+warp((p+.5)%1)*(1-w)
        return np.rint(self.base+(a-self.base)*self.mask[...,None]).clip(0,255).astype(np.uint8)
