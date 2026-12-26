"""Codec-matched quality review of exact previous RIFE output; no model execution.

Regenerate the original native source and verify all 900 exact original PNG
hashes, then compare decoded VP9 AI/linear/native sequences at the same profile.
This is a fidelity diagnostic, not physical GPU or final aesthetic approval.
"""
import argparse,hashlib,io,json,shutil,subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import cv2 as cv
import numpy as np
from PIL import Image,ImageDraw
from review_migration import plain
from safe_runner import require_new_paths
from plate import PlateScene
from temporal_verify import analyze

W,H,FPS,COUNT=640,360,60,1800
PIN='c7baa4d3080d14c2a255f42d7ecbc8dfe8807511bf45e8d42c530429884f4af1'
RECEIPT='92efbe30f3ccfe34a1c3f8e2fe4bf91503f143f1a92fb4b42ff9a1b8a466b3ba'
BASELINE='cc381d90808a73c0446d8eb35ffabe780ead7c1c349a1297100f3a15e19522a5'

def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def png_bytes(a,level):
    b=io.BytesIO();Image.fromarray(a).save(b,format='PNG',compress_level=level);return b.getvalue()
def mae(a,b):return float(np.mean(np.abs(a.astype(np.float32)-b.astype(np.float32))))
def encode(folder,out):
    subprocess.run(['ffmpeg','-v','error','-xerror','-nostdin','-n','-framerate','60','-start_number','0',
        '-i',str(folder/'%08d.png'),'-frames:v','1800','-an','-c:v','libvpx-vp9','-pix_fmt','yuv420p',
        '-crf','23','-b:v','0','-threads','2','-fs',str(512*1024**2),str(out)],check=True,timeout=900)
def samples(media,indices):
    expr='+'.join(f'eq(n\\,{i})' for i in indices)
    raw=subprocess.check_output(['ffmpeg','-v','error','-xerror','-nostdin','-threads','2','-i',str(media),
        '-vf','select='+expr,'-vsync','0','-pix_fmt','rgb24','-threads','1','-f','rawvideo','pipe:1'],timeout=180)
    if len(raw)!=len(indices)*W*H*3:raise ValueError('sample count mismatch')
    return np.frombuffer(raw,np.uint8).reshape(len(indices),H,W,3)
def review(root,out):
    root,out=map(plain,(root,out))
    seq=plain(root/'rife-inference-review/sequence')
    media=plain(seq/'rife-sequence.webm');receipt=plain(seq/'rife-sequence.json')
    if digest(media)!=PIN or digest(receipt)!=RECEIPT or digest(plain(seq/'native-baseline.webm'))!=BASELINE:
        raise ValueError('exact previous evidence differs')
    doc=json.loads(receipt.read_bytes())
    if (doc['sha256']!=PIN or doc['model']!='rife-v4.6' or doc['gpuId']!=-1 or doc['endpoint']!='loop'
        or (doc['width'],doc['height'],doc['sourceFps'],doc['outputFps'],doc['outputFrames'])!=(W,H,30,60,COUNT)
        or doc['approved'] or doc['installerEligible'] or len(doc['sourceSHA256'])!=900):
        raise ValueError('receipt profile mismatch')
    scene=PlateScene(plain(seq/'native-source/rain-glass-lenses-review.json'),W,H,30)
    require_new_paths((out,));out.mkdir()
    if shutil.disk_usage(out).free<4*1024**3:raise ValueError('insufficient staging disk')
    picks=[2*round(899*k/29)+1 for k in range(30)]
    truths=[];linear_raw=[];verified=0
    with TemporaryDirectory(prefix='.opsis-codec-compare-',dir=out) as d:
        stage=Path(d);linear=stage/'linear';native=stage/'native';linear.mkdir();native.mkdir()
        def frame(i):return cv.cvtColor(scene.frame(i/60),cv.COLOR_BGR2RGB)
        first=frame(0);a=first
        for i in range(900):
            b=first if i==899 else frame(2*i+2)
            if hashlib.sha256(png_bytes(a,1)).hexdigest()!=doc['sourceSHA256'][i]:
                raise ValueError('regenerated original source PNG differs at '+str(i))
            verified+=1
            if hashlib.sha256(png_bytes(a,6)).hexdigest()!=doc['frameProvenance'][2*i]['preEncodeSHA256']:
                raise ValueError('regenerated original staged PNG differs at '+str(i))
            mid=np.asarray(Image.blend(Image.fromarray(a),Image.fromarray(b),.5))
            truth=frame(2*i+1)
            for folder,img,index in ((linear,a,2*i),(native,a,2*i),(linear,mid,2*i+1),(native,truth,2*i+1)):
                Image.fromarray(img).save(folder/f'{index:08d}.png')
            if 2*i+1 in picks:truths.append(truth);linear_raw.append(mid)
            a=b
        l=out/'linear-vp9.webm';n=out/'native-vp9.webm'
        encode(linear,l);encode(native,n)
    reports={}
    for name,p in [('rife',media),('linear',l),('native',n)]:
        report=analyze(p,W,H,FPS,30)
        if report['metrics']['decodedFrames']!=COUNT:raise ValueError('full decode failed')
        reports[name]={'sha256':digest(p),'technicalVerdict':report['technicalVerdict'],'failures':report['failures'],'metrics':report['metrics']}
    actual=samples(media,picks);lin=samples(l,picks);native=samples(n,picks)
    rows=[]
    for j,k in enumerate(picks):
        truth=truths[j];rows.append({'outputIndex':k,'rifeVsUnencodedNativeMAE':mae(actual[j],truth),
            'linearVsUnencodedNativeMAE':mae(lin[j],truth),'nativeCodecMAE':mae(native[j],truth),
            'rifeVsDecodedNativeMAE':mae(actual[j],native[j]),'linearVsDecodedNativeMAE':mae(lin[j],native[j]),
            'unencodedLinearMAE':mae(linear_raw[j],truth)})
    names=[k for k in rows[0] if k!='outputIndex']
    mean={k:sum(r[k] for r in rows)/len(rows) for k in names}
    sheet=Image.new('RGB',(1280,4*202+40),'#171b24');draw=ImageDraw.Draw(sheet)
    for c,label in enumerate(('Native reference','Decoded native VP9','Decoded linear VP9','Decoded RIFE VP9')):
        draw.text((c*320+8,8),label,fill='white')
    for r,j in enumerate((0,10,20,29)):
        y=40+r*202
        draw.text((8,y),f"Frame {picks[j]}  |  Linear {rows[j]['linearVsUnencodedNativeMAE']:.4f}  RIFE {rows[j]['rifeVsUnencodedNativeMAE']:.4f}",fill='white')
        for c,img in enumerate((truths[j],native[j],lin[j],actual[j])):
            sheet.paste(Image.fromarray(img).resize((320,180),Image.Resampling.LANCZOS),(c*320,y+18))
    sheet.save(out/'codec-comparison.png')
    result={'schema':1,'scope':'exact prior CPU RIFE artifact, same VP9 profile; decoded quality diagnostic, not identical encoder binary unless separately established',
            'sourcePNGHashesVerified':verified,'stagedNativePNGHashesVerified':verified,'priorRifeSHA256':PIN,'priorReceiptSHA256':RECEIPT,
            'codec':'VP9 yuv420p CRF23 60fps threads2','sampleCount':len(rows),'samples':rows,'mean':mean,
            'rifeBetterThanLinearSamples':sum(r['rifeVsUnencodedNativeMAE']<r['linearVsUnencodedNativeMAE'] for r in rows),
            'fullDecode':reports,'comparisonSHA256':digest(out/'codec-comparison.png'),'newInferencePerformed':False,
            'physicalGPUCertified':False,'physicalQualityCertified':False,'approved':False,'installerEligible':False}
    (out/'codec-quality.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();print(json.dumps(review(a.root,a.out),indent=2))
