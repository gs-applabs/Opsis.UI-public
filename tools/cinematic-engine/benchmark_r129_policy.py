"""Deterministic mock-resource accounting, not GPU timings."""
import json
import numpy as np
from vulkan_immutable_cache import ImmutableGPUCache,MIB
from vulkan_cache_policy import PipelineObjects

class Resource:
    def destroy(self):pass

def run(smart):
    c=ImmutableGPUCache(8,smart_admission=smart)
    dynamic=np.zeros((6000,48),np.float32)
    static=np.ones_like(dynamic)
    tex=np.zeros((1024,1024,4),np.uint8)
    try:
        for i in range(60):
            c.begin(100*MIB);frame=[];dynamic[0,0]=i
            for role,a in [(('buffer','vertex',32),dynamic),(('buffer','vertex',32),static),(('material-texture','rgba8unorm'),tex)]:
                def create():
                    r=Resource();frame.append(r);return r
                c.get(role,(a,),create,frame)
            for r in frame:r.destroy()
        return c.report()
    finally:c.clear()

def benchmark():
    p=PipelineObjects()
    for i in range(60):
        for key in ('material-layout','shadow-layout','environment-layout','material-shader','shadow-shader','opaque-pipeline','shadow-pipeline'):
            p.get(key,object)
    return dict(frames=60,mockResources=True,baseline=run(False),smart=run(True),pipeline=p.report())

if __name__=='__main__':print(json.dumps(benchmark(),indent=2))
