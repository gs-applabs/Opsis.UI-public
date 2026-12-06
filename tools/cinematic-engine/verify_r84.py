"""Reload actual trained models and compare independent synthetic and real scene samples."""
import json
from pathlib import Path
import torch
import numpy as np
from compact_ai import baseline,predict,sample,load_candidate,sha, KINDS
from mechanical import MechanicalR2


def verify(folder):
    torch.set_num_threads(2)
    root=Path(folder);reports=[]
    scene=MechanicalR2(256,144,30)
    def frame(t):return torch.from_numpy(scene.frame(t)[:,:,::-1].copy()).permute(2,0,1).unsqueeze(0).float()/255
    for kind in KINDS:
        doc=json.loads((root/(kind+'.json')).read_text());net=load_candidate(kind,root/(kind+'.safetensors'),doc['weightsSHA256'])
        with torch.inference_mode():
            a,y=sample(kind,128,torch.Generator().manual_seed(8500));before=(baseline(kind,a)-y).square().mean().item();after=(predict(net,kind,a)-y).square().mean().item()
            if not 0<after<before:raise RuntimeError('independent held-out baseline comparison failed')
            actual=[]
            for t in (0.,7.25,15.123,29.9):
                y=frame(t)
                if kind=='sr2':a=torch.nn.functional.avg_pool2d(y,2)
                else:a=torch.cat((frame(t-1/60),frame(t+1/60)),dim=1)
                b=baseline(kind,a);q=predict(net,kind,a)
                if q.shape!=y.shape or not torch.isfinite(q).all():raise RuntimeError('invalid scene output')
                actual.append({'time':t,'baselineMSE':(b-y).square().mean().item(),'modelMSE':(q-y).square().mean().item()})
        reports.append({'kind':kind,'weightsSHA256':doc['weightsSHA256'],'independentSyntheticSamples':128,'baselineMSE':before,'modelMSE':after,'sceneSamples':actual})
    return {'scope':'actual CPU neural inference; original procedural training, Mechanical Time R2 out-of-domain samples','reports':reports,'productionEligible':False,'visualApproval':False}

if __name__=='__main__':
    import sys
    print(json.dumps(verify(sys.argv[1]),indent=2))
