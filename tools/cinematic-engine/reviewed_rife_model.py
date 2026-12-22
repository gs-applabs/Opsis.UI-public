"""Verify or explicitly acquire the selected, reviewed RIFE 4.6 source model.

This is model-only evidence. The existing ncnn_backend.verify_bundle remains
mandatory for any executable/runtime bundle; this tool cannot authorize it.
"""
import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, build_opener, HTTPRedirectHandler
from review_migration import plain
from safe_runner import require_new_paths

MANIFEST=Path(__file__).with_name('rife-v46-source-review.json')

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError('unexpected upstream redirect')

def check_bytes(data,item):
    if len(data)!=item['bytes']:
        raise ValueError('model source size mismatch: '+item['name'])
    git=hashlib.sha1(f'blob {len(data)}\0'.encode('ascii')+data).hexdigest()
    digest=hashlib.sha256(data).hexdigest()
    if git!=item['gitBlob'] or digest!=item['sha256']:
        raise ValueError('model source digest mismatch: '+item['name'])
    return digest

def graph(data):
    lines=data.decode('utf-8').splitlines()
    if lines[:2]!=['7767517','215 276'] or len(lines)!=217:
        raise ValueError('unexpected pinned NCNN graph header')
    produced=set();layer_names=set();inputs=[];consumed=set()
    for line in lines[2:]:
        kind,name,ni,no,*args=line.split()
        ni,no=int(ni),int(no)
        if not 0<=ni<=16 or not 1<=no<=16 or len(args)<ni+no or name in layer_names:
            raise ValueError('invalid layer shape')
        layer_names.add(name)
        bottom,top=args[:ni],args[ni:ni+no]
        if not set(bottom)<=produced or len(set(top))!=len(top) or produced.intersection(top):
            raise ValueError('invalid graph linkage')
        consumed.update(bottom);produced.update(top)
        if kind=='Input':inputs.extend(top)
    if len(produced)!=276 or inputs!=['in0','in1','in2'] or produced-consumed!={'out0'}:
        raise ValueError('unexpected model input/output graph')
    return {'layers':len(layer_names),'blobs':len(produced),'inputs':inputs,'outputs':['out0']}

def verify(root):
    root=plain(root)
    doc=json.loads(MANIFEST.read_text(encoding='utf-8'))
    files=doc['files']
    if not root.is_dir() or set(p.name for p in root.iterdir())!={x['name'] for x in files}:
        raise ValueError('model-only inventory mismatch')
    result=[]
    for item in files:
        p=plain(root/item['name'])
        if not p.is_file() or p.stat().st_size!=item['bytes']:
            raise ValueError('model source size mismatch: '+item['name'])
        result.append({'name':item['name'],'sha256':check_bytes(p.read_bytes(),item)})
    # Exact pinned texts establish model-v4.6-specific MIT provenance.
    readme=(root/'MODEL-UPSTREAM-README.md').read_text(encoding='utf-8')
    ncnn=(root/'NCNN-UPSTREAM-README.md').read_text(encoding='utf-8')
    if 'The content of these links is under the same MIT license as this project.' not in readme or 'v4.6 - 2022.9.26' not in readme or '| rife-v4.6 | 4.6 |' not in ncnn:
        raise ValueError('model version/license mapping missing')
    return {'model':doc['model'],'modelSourceVerified':True,'licenseEvidenceVerified':True,
            'files':result,'graph':graph((root/'flownet.param').read_bytes()),
            'runtimeBundleVerified':False,'actualInference':False,
            'physicalQualityCertified':False,'approved':False,'installerEligible':False}

def acquire(root):
    root=plain(root);require_new_paths((root,))
    if not root.parent.is_dir():raise ValueError('existing cache parent required')
    doc=json.loads(MANIFEST.read_text(encoding='utf-8'))
    opener=build_opener(NoRedirect())
    with TemporaryDirectory(prefix='.opsis-rife-',dir=root.parent) as tmp:
        stage=Path(tmp)/'model';stage.mkdir()
        for item in doc['files']:
            url='https://raw.githubusercontent.com/'+item['repository']+'/'+item['revision']+'/'+item['path']
            req=Request(url,headers={'User-Agent':'GS-App-Labs-OPSIS-model-source-review/1.0'})
            with opener.open(req,timeout=60) as res:
                data=res.read(item['bytes']+1)
            check_bytes(data,item)
            (stage/item['name']).write_bytes(data)
        report=verify(stage)
        require_new_paths((root,));stage.rename(root)
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--acquire',action='store_true',help='explicitly obtain six pinned upstream files if cache absent')
    a=p.parse_args()
    print(json.dumps(acquire(a.root) if a.acquire and not a.root.exists() else verify(a.root),indent=2))
