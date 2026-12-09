"""Experimental 2x residual model on original procedural textures and pinned review frames."""
import argparse, hashlib, json, tempfile, time
from pathlib import Path
import cv2 as cv
import torch
import torch.nn.functional as F
from safetensors.torch import save_file
from compact_ai import model, load_candidate, baseline
from safe_runner import require_new_paths, publish_outputs

VIDEO_SHA='68afd706f55f3ed6ff89d50a45adb9232117e9c1abbbf7f0cefd874b20345879'
TRAIN=tuple(range(15,435,35))+tuple(range(1365,1785,35))
HOLD=tuple(range(480,1320,70))

def digest(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def pairs(video):
    p=Path(video)
    if p.is_symlink() or not p.is_file() or not 0<p.stat().st_size<=64*1024**2 or digest(p)!=VIDEO_SHA:raise ValueError('review video identity mismatch')
    cap=cv.VideoCapture(str(p));images={};i=0
    try:
        if not cap.isOpened() or abs(cap.get(cv.CAP_PROP_FPS)-60)>.001:raise ValueError('expected 60 FPS')
        while i<=1800:
            ok,frame=cap.read()
            if not ok:break
            if frame.shape!=(360,640,3):raise ValueError('review dimensions mismatch')
            if i in TRAIN+HOLD:images[i]=torch.from_numpy(frame[:,:,::-1].copy()).permute(2,0,1).float()/255
            i+=1
    finally:cap.release()
    if i!=1800 or set(images)!=set(TRAIN+HOLD) or digest(p)!=VIDEO_SHA:raise ValueError('review video changed or incomplete')
    return torch.stack([images[i] for i in TRAIN]),torch.stack([images[i] for i in HOLD])

def textures(n,g):
    """Randomized sinusoidal, checker and edge targets; no fixture pixels."""
    x=torch.arange(40).view(1,1,1,40);y=torch.arange(40).view(1,1,40,1)
    def rand(*shape):return torch.rand(shape,generator=g)
    theta=rand(n,1,1,1)*6.2831853;freq=.18+rand(n,1,1,1)*2.1
    u=x*theta.cos()+y*theta.sin();v=-x*theta.sin()+y*theta.cos()
    p=rand(n,1,1,1)*6.2831853;q=rand(n,1,1,1)*6.2831853
    wave=torch.sin(u*freq+p);cross=torch.sin(v*(.15+rand(n,1,1,1)*1.8)+q)
    mode=torch.randint(3,(n,1,1,1),generator=g)
    pattern=torch.where(mode==0,wave,torch.where(mode==1,wave*cross,torch.tanh(wave*5)))
    return (.25+rand(n,3,1,1)*.5+(.04+rand(n,3,1,1)*.18)*pattern).clamp(0,1)

def base(target):return baseline('sr2',F.avg_pool2d(target,2))

def patch_pair(target,up,g,n):
    h,w=target.shape[-2:];idx=torch.randint(len(target),(n,),generator=g);ys=torch.randint(h-39,(n,),generator=g);xs=torch.randint(w-39,(n,),generator=g)
    return tuple(torch.stack([a[j,:,y:y+40,x:x+40] for j,y,x in zip(idx,ys,xs)]) for a in (up,target))

def train(video,folder,steps=300):
    if type(steps) is not int or not 1<=steps<=1000:raise ValueError('invalid steps')
    folder=Path(folder)
    if not folder.is_dir():raise ValueError('existing output directory required')
    weights=folder/'sr2-mixed.safetensors';meta=folder/'sr2-mixed.json';require_new_paths((weights,meta))
    torch.set_num_threads(2);cv.setNumThreads(1);torch.manual_seed(12201);torch.use_deterministic_algorithms(True);g=torch.Generator().manual_seed(12202)
    start=time.monotonic();targets,held=pairs(video);up=base(targets)
    net=model('sr2');torch.nn.init.zeros_(net[-1].weight);torch.nn.init.zeros_(net[-1].bias);opt=torch.optim.Adam(net.parameters(),lr=.001)
    for i in range(steps):
        a,b=patch_pair(targets,up,g,8);z=textures(8,g);x=base(z)
        opt.zero_grad(set_to_none=True)
        def loss(u,v):return ((u+net(u)).clamp(0,1)[:,:,4:-4,4:-4]-v[:,:,4:-4,4:-4]).square().mean()
        err=loss(a,b)+loss(x,z);err.backward();opt.step()
    net.eval()
    with tempfile.TemporaryDirectory(prefix='.opsis-sr-mixed-',dir=folder) as temp:
        p=Path(temp)/weights.name;j=Path(temp)/meta.name;save_file(net.state_dict(),str(p));sha=digest(p);load_candidate('sr2',p,sha)
        report={'schema':1,'architecture':'compact-residual-cnn-v1','profile':'mixed procedural texture and decoded mechanical training','sourceSHA256':VIDEO_SHA,'trainingCenters':TRAIN,'heldOutCenters':HOLD,'trainingSteps':steps,'weightsSHA256':sha,'weightsBytes':p.stat().st_size,'device':'cpu','torchVersion':torch.__version__,'seconds':time.monotonic()-start,'externalWeights':False,'productionEligible':False,'visualApproval':False}
        j.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');publish_outputs(((p,weights),(j,meta)))
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--video',required=True);p.add_argument('--folder',required=True);p.add_argument('--steps',type=int,default=300);a=p.parse_args();print(json.dumps(train(a.video,a.folder,a.steps),indent=2))
