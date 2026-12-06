"""Run actual trained midpoint checks and sampled higher-resolution evaluation."""
import json
from pathlib import Path
import time
import torch
from midpoint_v2 import load_model, infer, scene_triplets, evaluate
from midpoint_tiles import tiled
from compact_ai import sample
from mechanical import MechanicalR2


def verify(folder):
    torch.set_num_threads(2)
    root=Path(folder);doc=json.loads((root/'midpoint-v2.json').read_text());net=load_model(root/'midpoint-v2.safetensors',doc['weightsSHA256'])
    s,t=sample('midpoint',128,torch.Generator().manual_seed(8511));a,b=s.chunk(2,1)
    synthetic=evaluate(net,torch.stack([a,b,t],1))
    hold=evaluate(net,scene_triplets(doc['heldOutTimes']))
    reports=[]
    for w,h in ((960,540),(1920,1080),(3840,2160)):
        scene=MechanicalR2(w,h,30)
        def frame(t):return torch.from_numpy(scene.frame(t)[:,:,::-1].copy()).permute(2,0,1).unsqueeze(0).float()/255
        a,b,y=[frame(t) for t in (15.123-1/60,15.123+1/60,15.123)]
        before=float(((a+b)*.5-y).square().mean());start=time.monotonic();q=tiled(net,a,b);elapsed=time.monotonic()-start
        after=float((q-y).square().mean())
        reports.append({'size':[w,h],'time':15.123,'baselineMSE':before,'modelMSE':after,'inferenceSeconds':elapsed,'tile':128,'outputShape':list(q.shape)})
    return {'scope':'actual CPU midpoint inference; same-scene held-out times and sampled higher resolutions, not general scene validation','weightsSHA256':doc['weightsSHA256'],'heldOutScene':hold,'independentSynthetic':synthetic,'resolutionSamples':reports,'productionEligible':False,'visualApproval':False}

if __name__=='__main__':
    import sys
    print(json.dumps(verify(sys.argv[1]),indent=2))
