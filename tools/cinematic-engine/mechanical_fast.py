"""Candidate-only exact-pixel optimization of Mechanical Time R2.

The approved renderer is untouched. Lighting, geometry and frame timing are
unchanged; only the static bridge work and temporary array sizes are reduced.
"""
import numpy as np
from engine import phase
from mechanical import MechanicalR2, disc


class MechanicalFast(MechanicalR2):
    def __init__(self, w, h, d):
        super().__init__(w, h, d)
        self._bridge_regions = []
        # Non-overlapping bands; the zero-alpha exterior is an exact identity.
        for y in range(0, h, 64):
            end = min(y + 64, h)
            band = self.bridge[y:end]
            cols = np.flatnonzero(np.any(band != 0, axis=0))
            if not cols.size:
                continue
            x, stop = int(cols[0]), int(cols[-1]) + 1
            roi = (slice(y, end), slice(x, stop))
            alpha = band[:, x:stop, None]
            self._bridge_regions.append((roi, 1-alpha, self.bridgecolor[roi]*alpha))
        # The two original OpenCV inputs were non-contiguous views of 7 channels.
        # Copying once avoids repeated packing on each warp, preserving values.
        # Kept separate from the original gear objects to avoid modifying them.
        self._gear_inputs = [(np.ascontiguousarray(g.attr[:, :, :4]),
                              np.ascontiguousarray(g.attr[:, :, 4:])) for g in self.gears]

    def frame(self, t):
        p = phase(t, self.d)
        f = self.base.copy()
        for c, g, n, o, inputs in zip(self.centers, self.gears, self.turns, self.offsets, self._gear_inputs):
            draw_packed(g, inputs, f, c, n*p+o)
        for roi, inverse, foreground in self._bridge_regions:
            f[roi] = np.uint8(f[roi]*inverse+foreground)
        for c in self.centers:
            disc(f, c, self.module*1.75, [120,155,183], 'jewel')
        for x,y in self.bridge_screws:
            disc(f, (x*self.w,y*self.h), self.h*.016, [193,200,207])
        # Same multiply and truncation, bounded temporary size, no full-frame float copy.
        for y in range(0, self.h, 64):
            s = slice(y,min(y+64,self.h))
            f[s] = np.uint8(f[s]*self.vignette[s,:,None])
        return f


def draw_packed(g, inputs, dst, center, angle):
    import cv2 as cv
    from materials import shade
    h,w=g.h,g.w;cx,cy=center;x=max(0,int(cx-w/2));y=max(0,int(cy-h/2));x1=min(dst.shape[1],int(cx+w/2)+1);y1=min(dst.shape[0],int(cy+h/2)+1)
    if x1<=x or y1<=y:return
    M=cv.getRotationMatrix2D(((w-1)/2,(h-1)/2),-np.degrees(angle),1);M[:,2]+=[cx-(w-1)/2-x,cy-(h-1)/2-y]
    q1=cv.warpAffine(inputs[0],M,(x1-x,y1-y),flags=cv.INTER_LINEAR)
    q2=cv.warpAffine(inputs[1],M,(x1-x,y1-y),flags=cv.INTER_LINEAR)
    a=q2[:,:,2];den=np.maximum(a,.001);alb=q1[:,:,:3]/den[...,None];nx=q1[:,:,3]/den;ny=q2[:,:,0]/den;nz=q2[:,:,1]/den
    c,s=np.cos(angle),np.sin(angle);norm=np.dstack([c*nx-s*ny,s*nx+c*ny,nz]);norm/=np.maximum(np.linalg.norm(norm,axis=2,keepdims=True),.001)
    rgb=shade(norm,alb,g.roughness,g.metal);roi=dst[y:y1,x:x1];roi[:]=np.uint8(roi*(1-a[...,None])+rgb*a[...,None])
