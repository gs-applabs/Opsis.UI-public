"""Alpine Meadow review alternative: photo composition and bounded grass motion."""
import cv2 as cv
import numpy as np

CAMERA=(105.,2.,70.)


def gust_layers(rgb):
    h,w=rgb.shape[:2]
    xx=np.linspace(0,1,w,dtype=np.float32)[None,:]
    yy=np.linspace(0,1,h,dtype=np.float32)[:,None]
    r,g,b=rgb.astype(np.float32).transpose(2,0,1)
    green=np.clip((g-np.maximum(r,b)-2)/23,0,1)
    gate=np.clip((yy-.60)/.12,0,1)*np.clip((.995-yy)/.045,0,1)
    base=cv.GaussianBlur(green*gate,(0,0),max(1,h*.002))
    # Blur can spill above the conservative foreground anchor; clamp it again.
    base*=np.clip((yy-.60)/.025,0,1)
    zones=((0.,.34,3,.65,[.006,0.],[.022,-.005]),
           (.34,.67,4,.78,[.005,.001],[.018,-.003]),
           (.67,1.,5,.70,[.004,0.],[.021,-.004]))
    layers=[]
    for i,(left,right,cycles,scale,top,bottom) in enumerate(zones):
        weight=np.minimum(np.clip((xx-left)/.035,0,1),np.clip((right-xx)/.035,0,1))
        mask=np.uint8(np.clip(base*weight,0,1)*255)
        if np.count_nonzero(mask)<w*h*.004:raise ValueError('insufficient foreground coverage in gust zone')
        layers.append((f'gust-{i+1}',mask,{'mode':'motion_fields','cycles':cycles,
                       'second_half_scale':scale,'flow_top':top,'flow_bottom':bottom}))
    return layers
