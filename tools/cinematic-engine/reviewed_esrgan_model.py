"""Acquire official Real-ESRGAN NCNN model bytes for source-only review.

Cross-check identical model files independently packaged for Linux and Windows.
No downloaded executable is extracted, executed, or redistributed.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
import zipfile

from review_migration import plain
from safe_runner import require_new_paths

TAG='v0.2.5.0'
REV='37026f49824c5cf84062e7c6a5dd71445dcf610f'
TRAINING_REV='685d429c81888252bdb10f56c7754baededc3823'
BASE='https://github.com/xinntao/Real-ESRGAN/releases/download/'+TAG+'/'
ARCHIVES={
    'ubuntu':('realesrgan-ncnn-vulkan-20220424-ubuntu.zip',46931474,63494485),
    'windows':('realesrgan-ncnn-vulkan-20220424-windows.zip',45474481,63494469),
}
NOTICES={
    'NCNN-LICENSE.txt':('xinntao/Real-ESRGAN-ncnn-vulkan',REV,'LICENSE','e8ea6d78d0c63ae4038b7169e5d029e67ce9673b'),
    'NCNN-README.md':('xinntao/Real-ESRGAN-ncnn-vulkan',REV,'README.md','b7701f625beecc0644d1ccc9fc1306fd65f5f3e3'),
    'MODEL-SOURCE-LICENSE.txt':('xinntao/Real-ESRGAN',TRAINING_REV,'LICENSE','552a1eeaf01f4e7077013ed3496600c608f35202'),
    'MODEL-VIDEO-DOC.md':('xinntao/Real-ESRGAN',TRAINING_REV,'docs/anime_video_model.md','ba211acfaf066f9051bfa8a45ed224080afe83be'),
    'MODEL-SOURCE-README.md':('xinntao/Real-ESRGAN',TRAINING_REV,'README.md','5be56ef985f0da5abcb3baee5a5f35eec30ec33a'),
}
LOCK=Path(__file__).with_name('realesrgan-source-lock.json')
MAX_FILE=32*1024**2
MODEL_RE=re.compile(r'realesr-animevideov3(?:-x[234])?\.(?:param|bin)$')
def sha(x):return hashlib.sha256(x).hexdigest()
def get(url,limit):
    with urlopen(Request(url,headers={'User-Agent':'GS-App-Labs-model-source-review/1.0'}),timeout=90) as r:
        data=r.read(limit+1)
    if not 0<len(data)<=limit:raise ValueError('download size exceeds bound')
    return data

def extract(data):
    result={}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if len(z.infolist())>128:raise ValueError('archive inventory budget')
        for info in z.infolist():
            p=PurePosixPath(info.filename)
            if p.is_absolute() or '..' in p.parts or '\\' in info.filename or ':' in info.filename:
                raise ValueError('unsafe archive name')
            if not MODEL_RE.fullmatch(p.name):continue
            if 'models' not in p.parts or info.is_dir() or info.file_size>MAX_FILE or info.file_size<1 or p.name in result:
                raise ValueError('invalid model entry')
            if (info.external_attr>>16)&0o170000==0o120000:raise ValueError('model symlink')
            result[p.name]=z.read(info)
    if not result:raise ValueError('official release contains no matching model: '+', '.join(z.namelist())[:2000])
    stems={x.rsplit('.',1)[0] for x in result}
    if not all({s+'.bin',s+'.param'}<=set(result) for s in stems):raise ValueError('incomplete model pairs')
    for s in stems:
        graph=result[s+'.param'].decode('utf-8')
        lines=graph.splitlines()
        if len(lines)<3 or lines[0].strip()!='7767517' or not re.fullmatch(r'\d+\s+\d+',lines[1].strip()):
            raise ValueError('invalid NCNN graph header')
    return result

def review(out,reader=get):
    out=plain(out);require_new_paths((out,))
    actual={};archives=[]
    for os_name,(name,size,asset) in ARCHIVES.items():
        data=reader(BASE+name,size)
        expected=json.loads(LOCK.read_bytes())['archives'][os_name]
        if len(data)!=size or sha(data)!=expected['sha256']:raise ValueError('official release asset differs from reviewed exact bytes')
        actual[os_name]=extract(data)
        archives.append({'os':os_name,'releaseAssetId':asset,'url':BASE+name,'bytes':size,'sha256':sha(data)})
    if actual['ubuntu']!=actual['windows']:raise ValueError('cross-platform model bytes differ')
    files=actual['ubuntu'].copy()
    for name,(repo,rev,path,blob) in NOTICES.items():
        data=reader('https://raw.githubusercontent.com/'+repo+'/'+rev+'/'+path,1024**2)
        if hashlib.sha1(f'blob {len(data)}\0'.encode('ascii')+data).hexdigest()!=blob:
            raise ValueError('pinned source notice mismatch')
        files[name]=data
    if b'realesr-animevideov3' not in files['NCNN-README.md'] or b'realesr-animevideov3' not in files['MODEL-SOURCE-README.md'] or b'realesr-animevideov3' not in files['MODEL-VIDEO-DOC.md']:
        raise ValueError('model mapping missing')
    if {k:{'bytes':len(v),'sha256':sha(v)} for k,v in files.items()}!=json.loads(LOCK.read_bytes())['files']:raise ValueError('model files differ from reviewed pin')
    doc={'schema':1,'model':'realesr-animevideov3','sourceTag':TAG,'sourceCommit':REV,
         'trainingSourceCommit':TRAINING_REV,'archives':archives,
         'crossPlatformIdenticalModelBytes':True,'files':{k:{'bytes':len(v),'sha256':sha(v)} for k,v in sorted(files.items())},
         'licenseEvidence':'Official model distributed with MIT wrapper release; original model project BSD-3-Clause; exact notices retained. Separate model-weight distribution/third-party rights review still required before installation.',
         'actualInference':False,'runtimeBundleVerified':False,'rightsReviewed':False,'approved':False,'installerEligible':False}
    with TemporaryDirectory(prefix='.opsis-esrgan-',dir=out.parent) as tmp:
        stage=Path(tmp)/'model';stage.mkdir()
        for name,data in files.items():(stage/name).write_bytes(data)
        (stage/'source-review.json').write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8')
        require_new_paths((out,));stage.rename(out)
    return doc

def verify(root):
    root=plain(root);lock=json.loads(LOCK.read_bytes())
    if not root.is_dir() or set(p.name for p in root.iterdir())!=set(lock['files'])|{'source-review.json'}:
        raise ValueError('model-only inventory mismatch')
    for name,pin in lock['files'].items():
        p=plain(root/name)
        if not p.is_file() or p.stat().st_size!=pin['bytes'] or sha(p.read_bytes())!=pin['sha256']:
            raise ValueError('model file differs from reviewed pin: '+name)
    doc=json.loads((root/'source-review.json').read_bytes())
    if doc.get('files')!=lock['files'] or doc.get('crossPlatformIdenticalModelBytes') is not True:
        raise ValueError('acquisition receipt mismatch')
    archives=doc.get('archives',[])
    if {a['os']:{'bytes':a['bytes'],'sha256':a['sha256']} for a in archives}!=lock['archives']:
        raise ValueError('archive evidence mismatch')
    graphs={}
    for scale,expected in lock['graphHeaders'].items():
        name='realesr-animevideov3-'+scale+'.param'
        lines=(root/name).read_text(encoding='utf-8').splitlines()
        if lines[0]!='7767517' or list(map(int,lines[1].split()))!=expected or len(lines)!=expected[0]+2:
            raise ValueError('unexpected NCNN graph header')
        produced=set();consumed=set();names=set();inputs=[]
        for line in lines[2:]:
            kind,name,ni,no,*args=line.split();ni,no=int(ni),int(no)
            bottom,top=args[:ni],args[ni:ni+no]
            if not 0<=ni<=16 or not 1<=no<=16 or len(args)<ni+no or name in names or not set(bottom)<=produced or len(set(top))!=len(top) or produced.intersection(top):
                raise ValueError('invalid graph linkage')
            names.add(name);produced.update(top);consumed.update(bottom)
            if kind=='Input':inputs.extend(top)
        if len(produced)!=expected[1] or inputs!=['data'] or produced-consumed!={'output'}:
            raise ValueError('graph I/O mismatch')
        graphs[scale]={'layers':len(names),'blobs':len(produced),'inputs':inputs,'outputs':['output']}
    return {'model':lock['model'],'modelSourceVerified':True,'exactFilesVerified':len(lock['files']),
            'graphs':graphs,'licenseNoticesVerified':True,'runtimeBundleVerified':False,
            'actualInference':False,'distributionRightsReviewed':False,'approved':False,'installerEligible':False}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--verify-only',action='store_true')
    a=p.parse_args();print(json.dumps(verify(a.output) if a.verify_only else review(a.output),indent=2))
