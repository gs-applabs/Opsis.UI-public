"""Full-size deterministic texture fixture; no native-scene or GPU certification."""
import argparse,json,time
from pathlib import Path
import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image
from compact_ai import load_candidate,baseline
from sr_tiles import tiled_sr2
from evaluate_sr_mixed import rgb8
from safe_runner import require_new_paths

PROFILES=((1920,1080),(3840,2160))

def target(w,h):
    if (w,h) not in PROFILES:raise ValueError('unsupported profile')
    x=np.arange(w,dtype=np.float32)[None,:];y=np.arange(h,dtype=np.float32)[:,None]
    # Varying local frequency with sharp geometry and smooth gradients.
    pattern=np.sin(.18*x+1.6*x*x/(2*w)+.27*y)*np.cos(.19*y+.9*y*y/(2*h))
    mask=((x-w*.68)**2+(y-h*.53)**2)<(h*.21)**2
    rgb=np.empty((h,w,3),np.uint8)
    for i,c in enumerate((.17,.23,.31)):
        q=c+.15*x/w+.12*y/h+.13*pattern
        q=np.where(mask,.8-.17*i+.04*pattern,q)
        rgb[:,:,i]=np.clip(q*255+.5,0,255).astype(np.uint8)
    return rgb

def mse(a,b):
    if a.shape!=b.shape or a.dtype!=np.uint8 or b.dtype!=np.uint8:raise ValueError('mismatched RGB8')
    total=0.
    for i in range(0,len(a),128):
        d=(a[i:i+128].astype(np.float64)-b[i:i+128].astype(np.float64))/255
        total+=float(np.sum(d*d))
    return total/a.size

def evaluate(weights,sha,folder):
    folder=Path(folder);require_new_paths((folder,));folder.mkdir();torch.set_num_threads(2)
    net=load_candidate('sr2',weights,sha);rows=[]
    for w,h in PROFILES:
        ref=target(w,h);a=F.avg_pool2d(torch.from_numpy(ref).permute(2,0,1)[None].float()/255,2)
        b=rgb8(baseline('sr2',a));start=time.monotonic();q=rgb8(tiled_sr2(net,a,128));elapsed=time.monotonic()-start
        mb,mq=mse(b,ref),mse(q,ref)
        rows.append({'width':w,'height':h,'inputWidth':w//2,'inputHeight':h//2,'bicubicMSE':mb,'modelMSE':mq,'improvementPercent':100*(mb-mq)/mb if mb else None,'inferenceAndRGB8Seconds':elapsed})
        # Export a fixed central crop for visual inspection; don't present it as 4K media.
        for k,img in [('reference',ref),('bicubic',b),('mixed',q)]:
            Image.fromarray(img[h//2-128:h//2+128,w//2-256:w//2+256]).save(folder/f'{w}x{h}-{k}-crop.png')
        del a,b,q,ref
    d={'schema':1,'scope':'original synthetic RGB8 full-resolution reference; 2x area degradation; CPU tiled inference','weightsSHA256':sha,'profiles':rows,'approved':False,'nativeFrame':False,'physicalGPUCertified':False,'productionEligible':False}
    (folder/'resolution.json').write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8');return d

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('weights','sha','folder'):p.add_argument('--'+k,required=True)
    a=p.parse_args();print(json.dumps(evaluate(a.weights,a.sha,a.folder),indent=2))
