"""Train a multiscale midpoint candidate using only the pinned review clip's training quarters."""
import argparse,json,tempfile,time
from pathlib import Path
import cv2 as cv
import torch
from safetensors.torch import save_file
from compact_ai import sample
from midpoint_v2 import Midpoint,load_model
from train_midpoint_review import TRAIN,HOLD,VIDEO_SHA,digest,decode_triplets,scores
from safe_runner import require_new_paths,publish_outputs

NATIVE_HOLD=tuple(range(1081,1200,2))


def native_triplets(video):
    p=Path(video)
    if p.is_symlink() or not p.is_file() or p.stat().st_size>64*1024**2 or digest(p)!=VIDEO_SHA:raise ValueError('review source mismatch')
    needed={n+d for n in TRAIN+NATIVE_HOLD for d in (-1,0,1)};images={}
    cap=cv.VideoCapture(str(p));i=0
    try:
        if not cap.isOpened() or abs(cap.get(cv.CAP_PROP_FPS)-60)>.001:raise ValueError('review source fps')
        while i<=1800:
            ok,frame=cap.read()
            if not ok:break
            if frame.shape!=(360,640,3):raise ValueError('review source dimensions')
            if i in needed:images[i]=torch.from_numpy(frame[:,:,::-1].copy()).permute(2,0,1)
            i+=1
    finally:cap.release()
    if i!=1800 or set(images)!=needed or digest(p)!=VIDEO_SHA:raise ValueError('review source changed or incomplete')
    def stack(centers):return torch.stack([torch.stack([images[n-1],images[n+1],images[n]]) for n in centers])
    return stack(TRAIN),stack(NATIVE_HOLD)


def patches(data,g,count):
    h,w=data.shape[-2:];idx=torch.randint(len(data),(count,),generator=g);ys=torch.randint(h-31,(count,),generator=g);xs=torch.randint(w-31,(count,),generator=g)
    q=torch.stack([data[j,:,:,y:y+32,x:x+32] for j,y,x in zip(idx,ys,xs)])
    return q.float()/255 if q.dtype==torch.uint8 else q


def native_scores(net,triples):
    errors=[]
    with torch.inference_mode():
        for row in triples:
            a,b,y=(q[None].float()/255 for q in row)
            q=net(a,b)
            if not torch.isfinite(q).all():raise RuntimeError('invalid prediction')
            # Score the exported RGB8 result, not only floating-point output.
            ref=y.mul(255).round();base=((a+b)*127.5+.5).floor();model=(q*255+.5).floor()
            errors.append([float(((base-ref)/255).square().mean()),float(((model-ref)/255).square().mean())])
    b=sum(x[0] for x in errors)/len(errors);m=sum(x[1] for x in errors)/len(errors)
    return {'samples':len(errors),'baselineMSE':b,'modelMSE':m,'improvementPercent':100*(b-m)/b if b else None,'improvedSamples':sum(y<x for x,y in errors),'perSampleMSE':errors}


def train(video,folder,steps=1000):
    if type(steps) is not int or not 1<=steps<=1000:raise ValueError('invalid training steps')
    folder=Path(folder)
    if not folder.is_dir():raise ValueError('existing output directory required')
    weights=folder/'midpoint-v2-multiscale.safetensors';meta=folder/'midpoint-v2-multiscale.json';require_new_paths((weights,meta))
    torch.set_num_threads(2);cv.setNumThreads(1);torch.manual_seed(12111);torch.use_deterministic_algorithms(True);g=torch.Generator().manual_seed(12112)
    start=time.monotonic();low,low_test=decode_triplets(video);native,native_test=native_triplets(video)
    net=Midpoint();opt=torch.optim.Adam(net.parameters(),lr=.001)
    for i in range(steps):
        a,b,y=patches(native,g,12).unbind(1);la,lb,ly=patches(low,g,8).unbind(1);s,t=sample('midpoint',4,g);sa,sb=s.chunk(2,1)
        opt.zero_grad(set_to_none=True);loss=(net(a,b)-y).square().mean()+2*(net(la,lb)-ly).square().mean()+.03*(net(sa,sb)-t).square().mean();loss.backward();opt.step()
    net.eval()
    with tempfile.TemporaryDirectory(prefix='.opsis-v2-multiscale-',dir=folder) as temp:
        p=Path(temp)/weights.name;j=Path(temp)/meta.name;save_file(net.state_dict(),str(p));sha=digest(p);loaded=load_model(p,sha)
        lo=scores(loaded,low_test);hi=native_scores(loaded,native_test)
        if not lo['symmetric'] or not lo['staticIdentity']:raise RuntimeError('midpoint invariant failed')
        report={'schema':1,'architecture':'symmetric-motion-gated-cnn-v2','trainingProfile':'mixed 256x144 and 640x360','sourceSHA256':VIDEO_SHA,'trainingCenters':TRAIN,'lowHeldOutCenters':HOLD,'nativeHeldOutCenters':NATIVE_HOLD,'trainingSteps':steps,'weightsSHA256':sha,'weightsBytes':p.stat().st_size,'device':'cpu','torchVersion':torch.__version__,'lowHeldOut':lo,'nativeHeldOut':hi,'seconds':time.monotonic()-start,'externalWeights':False,'productionEligible':False,'visualApproval':False}
        j.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');publish_outputs(((p,weights),(j,meta)))
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--video',required=True);p.add_argument('--folder',required=True);p.add_argument('--steps',type=int,default=1000);a=p.parse_args();print(json.dumps(train(a.video,a.folder,a.steps),indent=2))
