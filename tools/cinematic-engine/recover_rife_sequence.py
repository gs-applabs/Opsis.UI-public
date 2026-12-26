"""Recover exact already-encoded RIFE sequence; never run untrusted binaries."""
import argparse,hashlib,json
from pathlib import Path
from temporal_verify import analyze
from review_contact_sheet import build
from review_migration import plain
from safe_runner import require_new_paths

PIN='447c115786e41eb618f89f5416252d4ff410084bebfb1728f21909898c9f7ab6'
MANIFEST='763880ba7a5c1d31274d72afd1b05433771b8bb091f870ee2603e5ed57ff0d0f'

def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def recover(root,out):
    root,out=map(plain,(root,out))
    media=plain(root/'sequence/rife-sequence.webm')
    receipt=plain(root/'sequence/rife-sequence.json')
    manifest=plain(root/'runtime-manifest.json')
    if digest(media)!=PIN or digest(manifest)!=MANIFEST:raise ValueError('recovered artifact digest differs')
    doc=json.loads(receipt.read_bytes())
    if (doc['sha256']!=PIN or doc['bundleManifestSHA256']!=MANIFEST or doc['model']!='rife-v4.6'
        or (doc['width'],doc['height'],doc['sourceFps'],doc['outputFps'],doc['outputFrames'],doc['durationSeconds'])!=(640,360,30,60,1800,30)
        or doc['endpoint']!='loop' or doc['gpuId']!=-1 or doc['approved'] or doc['installerEligible']):
        raise ValueError('recovered sequence profile mismatch')
    source=doc['sourceSHA256'];entries=doc['frameProvenance']
    if len(source)!=900 or len(entries)!=1800:raise ValueError('sequence counts')
    import re
    def sha(v):return isinstance(v,str) and re.fullmatch('[a-f0-9]{64}',v)
    if not all(map(sha,source)):raise ValueError('source hashes')
    for k,e in enumerate(entries):
        i=k//2;idx=[i,(i+1)%900] if k%2 else [i]
        label='AI-interpolated-midpoint' if k%2 else 'source-frame'
        if e['index']!=k or e['sourceIndices']!=idx or e['sourceSHA256']!=[source[x] for x in idx] or e['provenance']!=label or not sha(e['preEncodeSHA256']):
            raise ValueError('provenance mismatch at '+str(k))
    require_new_paths((out,));out.mkdir()
    report=analyze(media,640,360,60,30)
    p=out/'temporal.json';p.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    build(media,p,out/'shot-review.png')
    result={'schema':1,'originalRun':50995474953,'originalArtifact':17521144761,'actualSequenceRecovered':True,
            'mediaSHA256':PIN,'receiptSHA256':digest(receipt),'runtimeManifestSHA256':MANIFEST,
            'nativeFrames':900,'interpolatedFrames':900,'decodedFrames':report['metrics']['decodedFrames'],
            'temporalVerdict':report['technicalVerdict'],'failures':report['failures'],
            'lastPair':entries[-1]['sourceIndices'],'physicalQualityCertified':False,'approved':False,'installerEligible':False}
    (out/'recovery.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();print(json.dumps(recover(a.root,a.output),indent=2))
