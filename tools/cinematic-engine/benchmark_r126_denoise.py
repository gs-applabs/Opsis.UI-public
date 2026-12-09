"""Reproducible CPU-only synthetic R126 benchmark, not full-render timing."""
import argparse, json, time
import cv2 as cv
import numpy as np
from edge_denoise import EdgeDenoise

def benchmark(w,h):
    rng=np.random.default_rng(126)
    clean=np.empty((h,w,3),np.uint8)
    clean[:,:w//2]=[60,100,140];clean[:,w//2:]=[180,150,90]
    a=np.clip(clean.astype(np.float32)+rng.normal(0,5,clean.shape),0,255).astype(np.uint8)
    frames=[]
    for i in range(4):
        b=a.copy();b[64:112,64+i*16:112+i*16]=100;frames.append(b)
    times=[];outputs=[]
    for reuse in [False,True]:
        f=EdgeDenoise(strength=1,reuse=reuse)
        t=time.perf_counter();out=[f.process(x) for x in frames]
        times.append(time.perf_counter()-t);outputs.append(out)
    if not all(np.array_equal(x,y) for x,y in zip(*outputs)):
        raise AssertionError('cached and uncached results differ')
    result=EdgeDenoise(strength=1,reuse=False).process(a)
    mse=lambda x:float(np.mean((x.astype(np.float32)-clean)**2))
    return dict(width=w,height=h,frames=4,uncached=times[0],cached=times[1],
                speedup=times[0]/times[1],stats=f.stats,mseBefore=mse(a),
                mseAfter=mse(result),pixelExact=True,synthetic=True,filterOnly=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--uhd',action='store_true');a=p.parse_args()
    cv.setNumThreads(2)
    print(json.dumps(benchmark(*( (3840,2160) if a.uhd else (1920,1080) )),indent=2))
