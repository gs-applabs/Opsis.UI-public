"""Original OPSIS adaptive detail filter with exact temporal tile reuse."""
import cv2 as cv
import numpy as np

class AdaptiveDetail:
    def __init__(self, strength=.45, tile=256, reuse=True):
        if not isinstance(strength,(int,float)) or not np.isfinite(strength) or not 0<=strength<=1:
            raise ValueError('strength must be 0..1')
        if type(tile) is not int or not 32<=tile<=512 or type(reuse) is not bool:
            raise ValueError('invalid tile configuration')
        self.strength,self.tile,self.reuse=float(strength),tile,reuse
        self.previous=self.filtered=None
        self.stats={}

    def _filter(self, patch):
        # Shared signed luminance correction avoids independent channel sharpening.
        y=cv.cvtColor(patch,cv.COLOR_BGR2GRAY).astype(np.float32)
        avg=cv.blur(y,(3,3),borderType=cv.BORDER_REPLICATE)
        lo=cv.erode(y,None,borderType=cv.BORDER_REPLICATE)
        hi=cv.dilate(y,None,borderType=cv.BORDER_REPLICATE)
        contrast=hi-lo
        gain=self.strength*np.minimum(contrast/12,1)*np.maximum(0,1-contrast/96)
        delta=np.clip((y-avg)*gain,lo-y,hi-y)
        delta=np.clip(delta,-patch.min(axis=2).astype(np.float32),255-patch.max(axis=2).astype(np.float32))
        return (patch.astype(np.int16)+np.rint(delta).astype(np.int16)[...,None]).astype(np.uint8)

    def process(self, frame):
        if not isinstance(frame,np.ndarray) or frame.dtype!=np.uint8 or frame.ndim!=3 or frame.shape[2]!=3:
            raise ValueError('expected uint8 BGR frame')
        h,w=frame.shape[:2]
        if not 1<=w<=3840 or not 1<=h<=2160:
            raise ValueError('frame outside budget')
        if self.previous is not None and self.previous.shape!=frame.shape:
            self.previous=self.filtered=None
        result=np.empty_like(frame); reused=processed=0
        for y in range(0,h,self.tile):
            for x in range(0,w,self.tile):
                b,r=min(y+self.tile,h),min(x+self.tile,w)
                t,l=max(y-1,0),max(x-1,0)
                e,f=min(b+1,h),min(r+1,w)
                patch=frame[t:e,l:f]
                if self.reuse and self.previous is not None and np.array_equal(patch,self.previous[t:e,l:f]):
                    result[y:b,x:r]=self.filtered[y:b,x:r];reused+=1
                else:
                    result[y:b,x:r]=self._filter(patch)[y-t:b-t,x-l:r-l];processed+=1
        if self.reuse:
            self.previous=frame.copy();self.filtered=result.copy()
        self.stats={'reusedTiles':reused,'processedTiles':processed,'cacheBytes':2*frame.nbytes if self.reuse else 0}
        return result
