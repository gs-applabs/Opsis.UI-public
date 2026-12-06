"""Reproducible logical upload accounting; mock resources, not GPU timing."""
import json
import numpy as np
from vulkan_immutable_cache import ImmutableGPUCache,MIB

class Resource:
    def destroy(self):pass

def benchmark():
    c=ImmutableGPUCache(64)
    tex=np.full((1024,1024,4),128,np.uint8)
    verts=np.zeros((6000,48),np.float32)
    uv=np.zeros((6000,4),np.float32)
    uniform=np.zeros((8,),np.float32)
    try:
        for i in range(60):
            frame=[]
            c.begin(100*MIB)
            verts[0,0]=i
            for role,arr in [('tex',tex),('vertices',verts),('uv',uv),('uniform',uniform)]:
                def make():
                    r=Resource();frame.append(r);return r
                c.get(role,(arr,),make,frame)
            for r in frame:r.destroy()
        result=c.report()
        result.update(frames=60,mockResources=True,totalLogicalBytes=c.uploaded+c.saved,
                      avoidedFraction=c.saved/(c.uploaded+c.saved))
        return result
    finally:
        c.clear()

if __name__=='__main__':print(json.dumps(benchmark(),indent=2))
