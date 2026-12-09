"""CPU projection regression; numerical/diagnostic only, not physical validation."""
import hashlib
import json
import time
import numpy as np
from reactive_fire import ReactiveFireLoop
from combustion import project_fire, FireLoop


def verify():
    reports=[]
    for shape,frames in [((8,8,8),16),((12,16,16),48),((16,24,24),72)]:
        start=time.monotonic();f=ReactiveFireLoop(shape,frames);hashes=[];ma=me=0.
        for t in np.linspace(0,30,31):
            a,e=project_fire(f.sample(t,30))
            hashes.append(hashlib.sha256(a.tobytes()+e.tobytes()).hexdigest())
            if not np.isfinite(a).all() or not np.isfinite(e).all() or np.any(a<0) or np.any(a>1) or np.any(e<0) or np.any(e>1):
                raise RuntimeError('invalid projection')
            ma=max(ma,float(a.max()));me=max(me,float(e.max()))
        if hashes[0]!=hashes[-1] or len(set(hashes))<2 or f.mass_error>1e-8:
            raise RuntimeError('failed loop or species mass regression')
        reports.append(dict(shape=shape,simulationFrames=frames,seconds=time.monotonic()-start,massError=f.mass_error,maxAlpha=ma,maxEmission=me,uniqueSamples=len(set(hashes)),cacheBytes=f.cache.nbytes,loopExact=True))
    legacy=FireLoop((8,8,8),16,1);a,e=project_fire(legacy.sample(0,30))
    if not np.isfinite(a).all() or not np.isfinite(e).all():raise RuntimeError('legacy projection failed')
    return {'scope':'reduced numerical model and original projection only','profiles':reports,'legacyProjection':'PASS','physicalValidation':False,'visualApproval':False}


if __name__=='__main__':print(json.dumps(verify(),indent=2))
