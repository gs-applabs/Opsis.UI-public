"""Original small CPU neural candidates; synthetic training only, no release approval."""
import argparse
import hashlib
import io
import tempfile
import json
from pathlib import Path
import time
import torch
from torch import nn
import torch.nn.functional as F
from safetensors.torch import save_file, load
from safe_runner import require_new_paths, publish_outputs

KINDS = ('sr2', 'midpoint')


def model(kind):
    if kind not in KINDS:
        raise ValueError('unsupported neural task')
    channels = 3 if kind == 'sr2' else 6
    return nn.Sequential(nn.Conv2d(channels, 24, 3, padding=1), nn.ReLU(),
                         nn.Conv2d(24, 24, 3, padding=1), nn.ReLU(),
                         nn.Conv2d(24, 24, 3, padding=1), nn.ReLU(),
                         nn.Conv2d(24, 3, 3, padding=1))


def baseline(kind, a):
    return F.interpolate(a, scale_factor=2, mode='bicubic', align_corners=False).clamp(0,1) if kind == 'sr2' else (a[:,:3]+a[:,3:])/2


def predict(net, kind, a):
    b = baseline(kind,a)
    x = b if kind == 'sr2' else a
    return (b + net(x)).clamp(0,1)


def sample(kind, n, generator):
    """Original procedural soft shapes, gradients and stripes; no external assets."""
    def rand(*shape):
        return torch.rand(shape, generator=generator)
    x = torch.linspace(-1,1,32).reshape(1,1,1,32)
    y = torch.linspace(-1,1,32).reshape(1,1,32,1)
    bg = .1 + .3*rand(n,3,1,1)
    grad = .08*rand(n,3,1,1)*x + .08*rand(n,3,1,1)*y
    centers = rand(n,3,2,1,1)*1.5-.75
    velocity = (rand(n,3,2,1,1)-.5)*.24
    radius = .12+.25*rand(n,3,1,1,1)
    colors = .2+.8*rand(n,3,3,1,1)
    frequency = 3+8*rand(n,1,1,1)
    phase = 6.28*rand(n,1,1,1)
    def frame(t):
        q = bg+grad + .07*torch.sin(frequency*x+frequency*y+phase)
        for i in range(3):
            c=centers[:,i]+velocity[:,i]*t
            d=torch.sqrt((x-c[:,0:1])**2+(y-c[:,1:2])**2+1e-8)
            mask=torch.sigmoid((radius[:,i]-d)*42)
            q=q*(1-mask)+colors[:,i]*mask
        return q.clamp(0,1)
    target=frame(0)
    if kind=='sr2':
        a=F.avg_pool2d(target,2)
    elif kind=='midpoint':
        a=torch.cat([frame(-1),frame(1)],dim=1)
    else:
        raise ValueError('unsupported neural task')
    return a,target


def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def train(kind, folder, steps=350):
    if kind not in KINDS or type(steps) is not int or not 1<=steps<=1000:
        raise ValueError('invalid training request')
    folder=Path(folder)
    if not folder.is_dir():raise ValueError('output directory required')
    weights=folder/(kind+'.safetensors'); report=folder/(kind+'.json')
    if any(p.exists() or p.is_symlink() for p in (weights,report)):raise FileExistsError('refusing overwrite')
    torch.set_num_threads(2);torch.manual_seed(8401 if kind=='sr2' else 8402)
    torch.use_deterministic_algorithms(True)
    g=torch.Generator().manual_seed(8403 if kind=='sr2' else 8404)
    net=model(kind);opt=torch.optim.Adam(net.parameters(),lr=.001)
    start=time.monotonic()
    for _ in range(steps):
        a,y=sample(kind,12,g);opt.zero_grad(set_to_none=True)
        loss=F.l1_loss(predict(net,kind,a),y);loss.backward();opt.step()
    net.eval()
    with torch.inference_mode():
        a,y=sample(kind,128,torch.Generator().manual_seed(8499))
        before=F.mse_loss(baseline(kind,a),y).item()
        after=F.mse_loss(predict(net,kind,a),y).item()
        if not (0<after<before):raise RuntimeError('held-out neural candidate failed baseline')
    with tempfile.TemporaryDirectory(prefix=".opsis-ai-",dir=folder) as temp:
        staged=Path(temp)/weights.name; meta=Path(temp)/report.name
        save_file(net.state_dict(),str(staged))
        doc={'schema':1,'kind':kind,'architecture':'compact-residual-cnn-v1','trainingData':'original procedural synthetic shapes, gradients and stripes','externalWeights':False,'externalAssets':False,'trainingSteps':steps,'trainingBatch':12,'heldOutSamples':128,'baselineMSE':before,'modelMSE':after,'weightsSHA256':sha(staged),'weightsBytes':staged.stat().st_size,'parameters':sum(p.numel() for p in net.parameters()),'torchVersion':torch.__version__,'device':'cpu','seconds':time.monotonic()-start,'productionEligible':False,'manualVisualReviewRequired':True}
        with meta.open('x',encoding='utf-8') as f:json.dump(doc,f,indent=2);f.write('\n')
        publish_outputs(((staged,weights),(meta,report)))
    return doc


def load_candidate(kind, weights, expected_sha):
    weights=Path(weights)
    if kind not in KINDS or weights.is_symlink() or not weights.is_file() or weights.stat().st_size>1024*1024:
        raise ValueError('invalid or unpinned weights')
    with weights.open('rb') as f: raw=f.read(1024*1024+1)
    if len(raw)>1024*1024 or hashlib.sha256(raw).hexdigest()!=expected_sha:
        raise ValueError('invalid or unpinned weights')
    state=load(raw)
    net=model(kind)
    expected=net.state_dict()
    if set(state)!=set(expected) or any(t.shape!=expected[k].shape or t.dtype!=torch.float32 or not torch.isfinite(t).all() for k,t in state.items()):
        raise ValueError('invalid neural tensor inventory')
    net.load_state_dict(state,strict=True);net.eval()
    return net


def infer(kind, weights, expected_sha, a):
    if kind not in KINDS or not isinstance(a,torch.Tensor) or a.device.type!='cpu' or a.dtype!=torch.float32 or a.ndim!=4 or a.shape[0]!=1 or a.shape[1]!=(3 if kind=='sr2' else 6) or not 8<=a.shape[2]<=256 or not 8<=a.shape[3]<=256 or not torch.isfinite(a).all() or bool((a<0).any() or (a>1).any()):
        raise ValueError('invalid bounded CPU candidate input')
    net=load_candidate(kind,weights,expected_sha)
    with torch.inference_mode():
        result=predict(net,kind,a)
    if not torch.isfinite(result).all():raise RuntimeError('nonfinite output')
    return result


def image_candidate(kind, weights, expected_sha, source, output, second=None):
    """Explicit small-image WebP draft with immutable input/output provenance."""
    from PIL import Image
    import numpy as np
    output=Path(output);side=output.with_suffix('.json')
    if kind not in KINDS or not output.name.endswith('-AI-CANDIDATE.webp') or (kind=='midpoint')!=(second is not None):
        raise ValueError('invalid candidate request')
    require_new_paths((output,side))
    def read(path):
        p=Path(path)
        if p.is_symlink() or not p.is_file():raise ValueError('invalid input image')
        with p.open('rb') as f:raw=f.read(4*1024**2+1)
        if len(raw)>4*1024**2:raise ValueError('input file budget')
        with Image.open(io.BytesIO(raw)) as im:
            if im.format not in ('PNG','WEBP','JPEG') or getattr(im,'n_frames',1)!=1 or not 8<=im.width<=256 or not 8<=im.height<=256:
                raise ValueError('unsupported small image')
            q=torch.from_numpy(np.array(im.convert('RGB'),dtype=np.float32)).permute(2,0,1).unsqueeze(0)/255
        return q,hashlib.sha256(raw).hexdigest()
    a,h=read(source); hashes=[h]
    if second is not None:
        b,h=read(second);hashes.append(h)
        if a.shape!=b.shape:raise ValueError('input dimension mismatch')
        a=torch.cat((a,b),dim=1)
    q=infer(kind,weights,expected_sha,a)
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.opsis-ai-image-',dir=output.parent) as temp:
        staged=Path(temp)/'draft.webp';meta=Path(temp)/'draft.json'
        rgb=(q[0].permute(1,2,0).numpy()*255+.5).astype(np.uint8)
        Image.fromarray(rgb).save(staged,'WEBP',lossless=True)
        with Image.open(staged) as im:
            if not np.array_equal(np.array(im.convert('RGB')),rgb):raise RuntimeError('WebP roundtrip mismatch')
        doc={'schema':1,'kind':kind,'weightsSHA256':expected_sha,'inputSHA256':hashes,'outputSHA256':sha(staged),'width':rgb.shape[1],'height':rgb.shape[0],'frameProvenance':'AI-upscaled' if kind=='sr2' else 'AI-interpolated-midpoint','nativeFrame':False,'approved':False,'installerEligible':False,'productionEligible':False,'manualVisualReviewRequired':True}
        meta.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8')
        publish_outputs(((staged,output),(meta,side)))
    return doc


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('kind',choices=KINDS);p.add_argument('--folder',type=Path,required=True);p.add_argument('--steps',type=int,default=350);a=p.parse_args()
    print(json.dumps(train(a.kind,a.folder,a.steps),indent=2))
