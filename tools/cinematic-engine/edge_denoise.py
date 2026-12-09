"""Original OPSIS four-neighbor range-weighted denoiser and exact tile cache."""
import numpy as np
import cv2 as cv
from adaptive_detail import AdaptiveDetail


class EdgeDenoise(AdaptiveDetail):
    def __init__(self, strength=.65, threshold=32, tile=256, reuse=True):
        super().__init__(strength=strength,tile=tile,reuse=reuse)
        if type(threshold) is not int or not 4<=threshold<=96:
            raise ValueError('threshold must be 4..96')
        self.threshold=threshold
        # Integer range weights with a hard cutoff; no cross-edge contribution.
        d=np.arange(256,dtype=np.int32)
        self._weights=(np.maximum(threshold-d,0)**2*256//(threshold**2)).astype(np.int32)
        self._center=256

    def _filter(self, patch):
        if not self.strength:return patch.copy()
        h,w=patch.shape[:2]
        padded=cv.copyMakeBorder(patch,1,1,1,1,cv.BORDER_REPLICATE)
        accum=patch.astype(np.int32)*self._center
        total=np.full((h,w),self._center,np.int32)
        for dy,dx in ((0,1),(2,1),(1,0),(1,2)):
            neighbor=padded[dy:dy+h,dx:dx+w]
            distance=cv.absdiff(patch,neighbor).max(axis=2)
            weight=self._weights[distance]
            accum+=neighbor.astype(np.int32)*weight[...,None]
            total+=weight
        rounded=(accum+total[...,None]//2)//total[...,None]
        # Blend toward weighted average; strength 0 is an exact bypass.
        return np.rint(patch+(rounded-patch)*self.strength).astype(np.uint8)
