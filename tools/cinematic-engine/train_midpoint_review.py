"""Train a separate motion-gated midpoint candidate on pinned review video."""
import argparse, hashlib, json, tempfile, time
from pathlib import Path
import cv2 as cv
import torch
from safetensors.torch import save_file
from compact_ai import sample, load_candidate, predict
from midpoint_v2 import Midpoint, load_model
from safe_runner import require_new_paths, publish_outputs

VIDEO_SHA = '68afd706f55f3ed6ff89d50a45adb9232117e9c1abbbf7f0cefd874b20345879'
TRAIN = tuple(range(15,435,14))+tuple(range(1365,1785,14))
HOLD = tuple(range(465,1330,36))


def digest(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def decode_triplets(video):
    p=Path(video)
    if p.is_symlink() or not p.is_file() or not 0<p.stat().st_size<=64*1024**2 or digest(p)!=VIDEO_SHA:
        raise ValueError('review video identity mismatch')
    needed={n+d for n in TRAIN+HOLD for d in (-1,0,1)};images={}
    cap=cv.VideoCapture(str(p));i=0
    try:
        if not cap.isOpened() or abs(cap.get(cv.CAP_PROP_FPS)-60)>.001:raise ValueError('expected 60 FPS review video')
        while i<=1800:
            ok,frame=cap.read()
            if not ok:break
            if frame.shape!=(360,640,3):raise ValueError('expected 640x360 review video')
            if i in needed:
                rgb=cv.resize(frame,(256,144),interpolation=cv.INTER_AREA)[:,:,::-1].copy()
                images[i]=torch.from_numpy(rgb).permute(2,0,1).float()/255
            i+=1
    finally:cap.release()
    if i!=1800 or set(images)!=needed or digest(p)!=VIDEO_SHA:raise ValueError('review video changed or frame count mismatch')
    def stack(indices):return torch.stack([torch.stack([images[n-1],images[n+1],images[n]]) for n in indices])
    return stack(TRAIN),stack(HOLD)


def scores(net,triples):
    errors=[];reverse=True;static=True
    with torch.inference_mode():
        for a,b,y in triples:
            a,b,y=a[None],b[None],y[None];out=net(a,b);base=(a+b)*.5
            if not torch.isfinite(out).all():raise RuntimeError('invalid prediction')
            reverse=reverse and torch.equal(out,net(b,a));static=static and torch.equal(a,net(a,a))
            errors.append([float((base-y).square().mean()),float((out-y).square().mean())])
    b=sum(x[0] for x in errors)/len(errors);m=sum(x[1] for x in errors)/len(errors)
    return {'samples':len(errors),'baselineMSE':b,'modelMSE':m,'improvementPercent':100*(b-m)/b if b else None,'improvedSamples':sum(y<x for x,y in errors),'symmetric':reverse,'staticIdentity':static,'perSampleMSE':errors}


def train(video,folder,steps=600,v1=None,v1_sha=None):
    if type(steps) is not int or not 1<=steps<=1000 or (v1 is None)!=(v1_sha is None):raise ValueError('invalid training request')
    folder=Path(folder)
    if not folder.is_dir():raise ValueError('existing output directory required')
    weights=folder/'midpoint-v2-review.safetensors';meta=folder/'midpoint-v2-review.json';require_new_paths((weights,meta))
    cv.setNumThreads(1);torch.set_num_threads(2);torch.manual_seed(12101);torch.use_deterministic_algorithms(True);g=torch.Generator().manual_seed(12102)
    start=time.monotonic();training,held=decode_triplets(video)
    net=Midpoint();opt=torch.optim.Adam(net.parameters(),lr=.001)
    for i in range(steps):
        ids=torch.randint(len(training),(12,),generator=g);ys=torch.randint(113,(12,),generator=g);xs=torch.randint(225,(12,),generator=g)
        q=torch.stack([training[j,:,:,y:y+32,x:x+32] for j,y,x in zip(ids,ys,xs)])
        a,b,y=q.unbind(1)
        if i%2:a,b,y=[v.flip(-1) for v in (a,b,y)]
        s,t=sample('midpoint',4,g);sa,sb=s.chunk(2,1)
        opt.zero_grad(set_to_none=True);loss=30*(net(a,b)-y).square().mean()+(net(sa,sb)-t).square().mean();loss.backward();opt.step()
    net.eval()
    with tempfile.TemporaryDirectory(prefix='.opsis-v2-review-',dir=folder) as temp:
        p=Path(temp)/weights.name;j=Path(temp)/meta.name;save_file(net.state_dict(),str(p));sha=digest(p);loaded=load_model(p,sha)
        result=scores(loaded,held)
        if not result['symmetric'] or not result['staticIdentity']:raise RuntimeError('midpoint invariant failed')
        report={'schema':1,'architecture':'symmetric-motion-gated-cnn-v2','sourceSHA256':VIDEO_SHA,'sourceScope':'decoded R114 review VP9 at 256x144, same scene temporal holdout','trainingCenters':TRAIN,'heldOutCenters':HOLD,'trainingSteps':steps,'trainingBatch':12,'syntheticBatch':4,'weightsSHA256':sha,'weightsBytes':p.stat().st_size,'torchVersion':torch.__version__,'device':'cpu','heldOut':result,'productionEligible':False,'visualApproval':False,'externalWeights':False}
        if v1 is not None:
            prior=load_candidate('midpoint',v1,v1_sha);report['v1SameHoldout']=scores(lambda a,b:predict(prior,'midpoint',torch.cat((a,b),1)),held)
        report['seconds']=time.monotonic()-start;j.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');publish_outputs(((p,weights),(j,meta)))
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--video',type=Path,required=True);p.add_argument('--folder',type=Path,required=True);p.add_argument('--steps',type=int,default=600);p.add_argument('--v1',type=Path);p.add_argument('--v1-sha');a=p.parse_args();print(json.dumps(train(a.video,a.folder,a.steps,a.v1,a.v1_sha),indent=2))
