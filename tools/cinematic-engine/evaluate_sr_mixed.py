"""Compare pinned SR2 candidates against an identical bicubic baseline."""
import argparse,json,time
from pathlib import Path
import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image
from compact_ai import load_candidate
from ai_quality_benchmark import CASES,scene,metrics
from train_sr_mixed import pairs,base,VIDEO_SHA
from safe_runner import require_new_paths


def rgb8(a):return (a[0].permute(1,2,0).clamp(0,1).numpy()*255+.5).astype(np.uint8)


def scores(target,old,new):
    if target.ndim!=4 or target.shape[:2]!=(1,3) or target.shape[-2]%2 or target.shape[-1]%2:raise ValueError('invalid target')
    with torch.inference_mode():
        b=base(target);p=(b+old(b)).clamp(0,1);q=(b+new(b)).clamp(0,1)
    if not torch.isfinite(p).all() or not torch.isfinite(q).all():raise RuntimeError('invalid neural prediction')
    y=rgb8(target);out={k:rgb8(v) for k,v in [('bicubic',b),('r120',p),('mixed',q)]}
    d={k:metrics(v,y) for k,v in out.items()};m=d['bicubic']['mse']
    d['improvementPercent']={k:100*(m-d[k]['mse'])/m if m else None for k in ('r120','mixed')}
    return d,dict(out,target=y,low=rgb8(F.avg_pool2d(target,2)))


def evaluate(video,old_weights,old_sha,new_weights,new_sha,folder):
    folder=Path(folder);require_new_paths((folder,));folder.mkdir()
    torch.set_num_threads(2);old=load_candidate('sr2',old_weights,old_sha);new=load_candidate('sr2',new_weights,new_sha)
    start=time.monotonic();_,held=pairs(video);report={'schema':1,'sourceSHA256':VIDEO_SHA,'r120SHA256':old_sha,'mixedSHA256':new_sha,'scope':'2x area degradation; RGB8 scoring with same PyTorch bicubic for all models; decoded scene references','cases':{},'mechanical':[],'approved':False,'productionEligible':False,'physicalGPUCertified':False}
    def save(name,images):
        for k,q in images.items():Image.fromarray(q).save(folder/f'{name}-{k}.png')
    for case in CASES:
        y=torch.from_numpy(np.array(scene(case,0))).permute(2,0,1)[None].float()/255
        report['cases'][case],ims=scores(y,old,new);save(case,ims)
    for i,y in enumerate(held):
        d,ims=scores(y[None],old,new);report['mechanical'].append(d)
        if i in (0,6,11):save(f'mechanical-{i:02d}',ims)
    m={k:float(np.mean([d[k]['mse'] for d in report['mechanical']])) for k in ('bicubic','r120','mixed')};report['mechanicalMeanMSE']=m
    report['mechanicalImprovementPercent']={k:100*(m['bicubic']-m[k])/m['bicubic'] for k in ('r120','mixed')}
    report['seconds']=time.monotonic()-start
    (folder/'evaluation.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('video','old-weights','old-sha','new-weights','new-sha','folder'):p.add_argument('--'+k,required=True)
    a=p.parse_args();d=evaluate(a.video,a.old_weights,a.old_sha,a.new_weights,a.new_sha,a.folder)
    print(json.dumps({k:v for k,v in d.items() if k!='mechanical'},indent=2))
