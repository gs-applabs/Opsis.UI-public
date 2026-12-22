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
        if len(data)!=size:raise ValueError('official release asset size changed')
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
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();print(json.dumps(review(a.output),indent=2))
