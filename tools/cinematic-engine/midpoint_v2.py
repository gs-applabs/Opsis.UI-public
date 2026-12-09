"""Experimental symmetric motion-gated midpoint CNN; CPU authoring only."""
import hashlib
import json
from pathlib import Path
import tempfile
import torch
from torch import nn
from safetensors.torch import save_file, load
from safe_runner import require_new_paths, publish_outputs
from compact_ai import sample


class Midpoint(nn.Module):
    def __init__(self):
        super().__init__()
        self.net=nn.Sequential(nn.Conv2d(6,24,3,padding=1),nn.ReLU(),
            nn.Conv2d(24,24,3,padding=1),nn.ReLU(),nn.Conv2d(24,24,3,padding=1),nn.ReLU(),nn.Conv2d(24,3,3,padding=1))
        nn.init.zeros_(self.net[-1].weight);nn.init.zeros_(self.net[-1].bias)

    def forward(self,a,b):
        mean=(a+b)*.5;delta=(a-b).abs()
        gate=torch.nn.functional.max_pool2d(delta.amax(dim=1,keepdim=True),7,1,3)
        return (mean+self.net(torch.cat((mean,delta),1))*gate).clamp(0,1)


def load_model(weights,sha256):
    p=Path(weights)
    if p.is_symlink() or not p.is_file():raise ValueError('invalid weights')
    with p.open('rb') as f:raw=f.read(1024**2+1)
    if len(raw)>1024**2 or hashlib.sha256(raw).hexdigest()!=sha256:raise ValueError('weight digest mismatch')
    net=Midpoint();state=load(raw);expected=net.state_dict()
    if set(state)!=set(expected) or any(t.shape!=expected[k].shape or t.dtype!=torch.float32 or not torch.isfinite(t).all() for k,t in state.items()):raise ValueError('invalid tensor inventory')
    net.load_state_dict(state,strict=True);return net.eval()


def infer(net,a,b):
    for q in (a,b):
        if not isinstance(q,torch.Tensor) or q.device.type!='cpu' or q.dtype!=torch.float32 or q.ndim!=4 or q.shape[0]!=1 or q.shape[1]!=3 or not 8<=q.shape[2]<=256 or not 8<=q.shape[3]<=256 or not torch.isfinite(q).all() or bool((q<0).any() or (q>1).any()):raise ValueError('invalid bounded CPU frame')
    if a.shape!=b.shape:raise ValueError('frame size mismatch')
    with torch.inference_mode():q=net(a,b)
    if q.shape!=a.shape or not torch.isfinite(q).all():raise RuntimeError('invalid midpoint')
    return q


def scene_triplets(times):
    from mechanical import MechanicalR2
    scene=MechanicalR2(256,144,30)
    def frame(t):return torch.from_numpy(scene.frame(t)[:,:,::-1].copy()).permute(2,0,1).float()/255
    return torch.stack([torch.stack([frame(t-1/60),frame(t+1/60),frame(t)]) for t in times])


def evaluate(net,triplets):
    a,b,y=triplets.unbind(1)
    with torch.inference_mode():
        base=((a+b)*.5-y).square().mean((1,2,3));model=(net(a,b)-y).square().mean((1,2,3))
    return {'samples':len(base),'baselineMSE':float(base.mean()),'modelMSE':float(model.mean()),'improvedSamples':int((model<base).sum())}


def train(folder,steps=400):
    if type(steps) is not int or not 1<=steps<=1000:raise ValueError('invalid steps')
    folder=Path(folder);weights=folder/'midpoint-v2.safetensors';meta=folder/'midpoint-v2.json';require_new_paths((weights,meta))
    if not folder.is_dir():raise ValueError('existing output directory required')
    torch.set_num_threads(2);torch.manual_seed(8501);torch.use_deterministic_algorithms(True);g=torch.Generator().manual_seed(8502)
    # Hold out the middle half of the 30s timeline, not random crops of validation frames.
    times=[.25+i*.23 for i in range(30)]+[22.75+i*.23 for i in range(30)]
    triplets=scene_triplets(times)
    net=Midpoint();opt=torch.optim.Adam(net.parameters(),lr=.001)
    for i in range(steps):
        idx=torch.randint(len(triplets),(12,),generator=g);ys=torch.randint(113,(12,),generator=g);xs=torch.randint(225,(12,),generator=g)
        q=torch.stack([triplets[j,:,:,y:y+32,x:x+32] for j,y,x in zip(idx,ys,xs)])
        a,b,y=q.unbind(1)
        if i%2:a,b,y=[v.flip(-1) for v in (a,b,y)]
        s,t=sample('midpoint',4,g);sa,sb=s.chunk(2,1)
        opt.zero_grad(set_to_none=True)
        loss=(net(a,b)-y).square().mean()*30+(net(sa,sb)-t).square().mean()
        loss.backward();opt.step()
    net.eval()
    hold=[8+i*14/15 for i in range(16)]
    actual=evaluate(net,scene_triplets(hold))
    s,t=sample('midpoint',128,torch.Generator().manual_seed(8510));a,b=s.chunk(2,1)
    synthetic=evaluate(net,torch.stack([a,b,t],1))
    with tempfile.TemporaryDirectory(prefix='.opsis-midpoint-',dir=folder) as temp:
        p=Path(temp)/weights.name;j=Path(temp)/meta.name;save_file(net.state_dict(),str(p))
        report={'schema':1,'architecture':'symmetric-motion-gated-cnn-v2','device':'cpu','torchVersion':torch.__version__,'trainingSteps':steps,'trainingTimes':times,'heldOutTimes':hold,'scene':actual,'synthetic':synthetic,'weightsSHA256':hashlib.sha256(p.read_bytes()).hexdigest(),'parameters':sum(x.numel() for x in net.parameters()),'weightsBytes':p.stat().st_size,'externalWeights':False,'productionEligible':False,'visualApproval':False}
        j.write_text(json.dumps(report,indent=2)+'\n');publish_outputs(((p,weights),(j,meta)))
    return report


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--folder',type=Path,required=True);p.add_argument('--steps',type=int,default=400);a=p.parse_args();print(json.dumps(train(a.folder,a.steps),indent=2))
