"""Deterministic original quality fixtures for SR and midpoint drafts, not approval."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import numpy as np
from PIL import Image

CASES = ('subpixel', 'occlusion', 'fine-detail', 'static')
W,H = 256,144


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def scene(case,t):
    if case not in CASES or t not in (-1,0,1):
        raise ValueError('unknown fixture or phase')
    y,x=np.mgrid[:H,:W].astype(np.float64)
    rgb=np.stack((.15+.18*x/W,.20+.16*y/H,.28+.10*x/W),axis=-1)
    if case=='fine-detail':
        stripes=.13*np.sin((x-t*1.25)*1.8)*np.cos(y*.82)
        rgb+=stripes[...,None]
    shift=0 if case=='static' else t*(8 if case=='occlusion' else 1.25)
    alpha=np.clip(22.5-np.hypot(x-104-shift,y-71),0,1)[...,None]
    rgb=rgb*(1-alpha)+np.array([.92,.52,.13])*alpha
    if case=='occlusion':
        cover=np.clip(13.5-np.abs(x-108),0,1)*np.clip(35.5-np.abs(y-72),0,1)
        rgb=rgb*(1-cover[...,None])+np.array([.12,.65,.79])*cover[...,None]
    return Image.fromarray(np.uint8(np.clip(rgb,0,1)*255+.5),'RGB')


def metrics(candidate,target,mask=None):
    a,b=np.asarray(candidate),np.asarray(target)
    if a.shape!=b.shape or a.ndim!=3 or a.shape[-1]!=3 or a.dtype!=np.uint8 or b.dtype!=np.uint8:
        raise ValueError('expected matching RGB8 images')
    d=(a.astype(np.float64)-b.astype(np.float64))/255
    if mask is not None:
        mask=np.asarray(mask)
        if mask.dtype!=np.bool_ or mask.shape!=a.shape[:2]:raise ValueError('invalid metric mask')
        if not mask.any():return None
        d=d[mask]
    mse=float(np.mean(d*d));mae=float(np.mean(np.abs(d)))
    return {'mse':mse,'mae':mae,'psnrDb':None if mse==0 else float(-10*np.log10(mse)),'exact':mse==0}


def compare(candidate,target,baseline,first=None,second=None):
    a,b,c=(np.asarray(im) for im in (candidate,target,baseline))
    result={'candidate':metrics(a,b),'baseline':metrics(c,b)}
    m=result['baseline']['mse'];n=result['candidate']['mse']
    result['mseImprovementPercent']=100*(m-n)/m if m else None
    def edge_error(q):
        q=q.astype(np.float64)/255;ref=b.astype(np.float64)/255
        return float(sum(np.abs(np.diff(q,axis=k)-np.diff(ref,axis=k)).mean() for k in (0,1))/2)
    result['gradientMAE']={'candidate':edge_error(a),'baseline':edge_error(c)}
    if (first is None)!=(second is None):raise ValueError('both endpoint images required')
    if first is not None:
        f,s=np.asarray(first),np.asarray(second)
        if f.shape!=b.shape or s.shape!=b.shape or f.dtype!=np.uint8 or s.dtype!=np.uint8:raise ValueError('invalid endpoints')
        moving=np.max(np.abs(f.astype(np.int16)-s.astype(np.int16)),axis=-1)>8
        result['motionPixels']=int(moving.sum())
        for name,mask in [('motion',moving),('stable',~moving)]:
            result[name]={'candidate':metrics(a,b,mask),'baseline':metrics(c,b,mask)}
    return result


def prepare(folder):
    folder=Path(folder);folder.mkdir(parents=False,exist_ok=False)
    manifest={'schema':1,'scope':'original synthetic held-out reference fixtures; not production approval','cases':[]}
    for case in CASES:
        a,b,y=(scene(case,t) for t in (-1,1,0))
        files={'first':a,'second':b,'target':y,'low':y.resize((W//2,H//2),Image.Resampling.BOX),
               'midpointBaseline':Image.blend(a,b,.5)}
        files['srBaseline']=files['low'].resize((W,H),Image.Resampling.BICUBIC)
        row={'id':case,'files':{}}
        for key,image in files.items():
            p=folder/f'{case}-{key}.png';image.save(p)
            row['files'][key]={'file':p.name,'sha256':digest(p)}
        manifest['cases'].append(row)
    (folder/'fixtures.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    return manifest


def evaluate(folder,outputs,kind):
    if kind not in ('rife','realesrgan'):raise ValueError('unknown backend')
    folder,outputs=Path(folder),Path(outputs)
    manifest_path=folder/'fixtures.json'
    if manifest_path.is_symlink() or not manifest_path.is_file() or manifest_path.stat().st_size>1024**2:raise ValueError('invalid fixture manifest')
    raw=manifest_path.read_bytes();manifest=json.loads(raw)
    if [x['id'] for x in manifest['cases']]!=list(CASES):raise ValueError('fixture inventory mismatch')
    report={'schema':1,'kind':kind,'fixtureManifestSHA256':hashlib.sha256(raw).hexdigest(),'cases':[],'approved':False,'productionEligible':False,'physicalGPUCertified':False,'manualVisualReviewRequired':True}
    def read(path,sha,size=(W,H)):
        if path.is_symlink() or not path.is_file():raise ValueError('invalid image path')
        with path.open('rb') as f:data=f.read(8*1024**2+1)
        if len(data)>8*1024**2 or hashlib.sha256(data).hexdigest()!=sha:raise ValueError('fixture/output digest mismatch')
        with Image.open(io.BytesIO(data)) as im:
            if im.size!=size or getattr(im,'n_frames',1)!=1:raise ValueError('unexpected image profile')
            return im.convert('RGB')
    for row in manifest['cases']:
        case=row['id'];f=row['files']
        def fixture(key):
            p=folder/f'{case}-{key}.png'
            if f[key]['file']!=p.name:raise ValueError('fixture filename mismatch')
            return read(p,f[key]['sha256'],(W//2,H//2) if key=='low' else (W,H))
        keys=['first','second'] if kind=='rife' else ['low']
        endpoints=[fixture(k) for k in keys]
        p=outputs/f'{case}.webp';side=p.with_suffix('.json')
        if side.is_symlink() or side.stat().st_size>1024**2:raise ValueError('invalid candidate report')
        d=json.loads(side.read_text(encoding='utf-8'))
        if (d.get('backend')!=kind or d.get('inputSHA256')!=[f[k]['sha256'] for k in keys]
            or d.get('approved') is not False or d.get('nativeFrame') is not False
            or d.get('frameProvenance')!=('AI-interpolated-midpoint' if kind=='rife' else 'AI-upscaled')):
            raise ValueError('candidate provenance mismatch')
        q=read(p,d['outputSHA256']);y=fixture('target');base=fixture('midpointBaseline' if kind=='rife' else 'srBaseline')
        scores=compare(q,y,base,*(endpoints if kind=='rife' else []))
        report['cases'].append({'id':case,'outputSHA256':d['outputSHA256'],'metrics':scores})
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('prepare');a.add_argument('--folder',type=Path,required=True)
    a=sub.add_parser('evaluate');a.add_argument('--folder',type=Path,required=True);a.add_argument('--outputs',type=Path,required=True);a.add_argument('--kind',choices=('rife','realesrgan'),required=True);a.add_argument('--report',type=Path,required=True)
    a=p.parse_args()
    if a.command=='prepare':print(json.dumps(prepare(a.folder),indent=2))
    else:
        d=evaluate(a.folder,a.outputs,a.kind)
        with a.report.open('x',encoding='utf-8') as f:json.dump(d,f,indent=2);f.write('\n')
        print(json.dumps(d,indent=2))
