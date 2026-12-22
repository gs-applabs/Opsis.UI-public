"""Hosted, source-built RIFE 4.6 CPU diagnostic using the existing adapter.

Not an installer, runtime binary distribution, physical GPU certificate or
model-approval override. Only the exact pinned source checkout is accepted.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import time

import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw

from asset_registry import git_blob
from ncnn_manifest import prepare
from ncnn_backend import enhance, verify_bundle
from reviewed_rife_model import verify as verify_model
from review_migration import plain
from safe_runner import require_new_paths
from mechanical import MechanicalR2

REVISION='a7532fc3f9f8f008cd6eecd6f2ffe2a9698e0cf7'
PINS={
    '.':REVISION,
    'src/ncnn':'b4ba207c18d3103d6df890c0e3a97b469b196b26',
    'src/libwebp':'5abb55823bb6196a918dd87202b2f32bbaff4c18',
    'src/ncnn/glslang':'86ff4bca1ddc7e2262f119c16e7228d0efb67610',
    'src/ncnn/python/pybind11':'70a58c577eaf067748c2ec31bfd0b0a614cffba6',
}
NOTICES={
    'LICENSE':'21c2dd16c4decc83f0d7ac81dd99cc8b58275c61',
    'src/ncnn/LICENSE.txt':'2eb0363c72e0a07c560ae22bc6cda8b9d57d7352',
    'src/libwebp/COPYING':'7a6f99547d4d6b4c5e6d5321acfaeba313e08de3',
    'src/libwebp/PATENTS':'caedf607e95ae4c3dc84d057fddcc301cd0e4863',
    'src/ncnn/glslang/LICENSE.txt':'054e68a4614e3ee255f13730319b8c7a1fe10182',
}


def git(root,*args):
    return subprocess.check_output(['git','-C',str(root),*args],text=True,timeout=30).strip()


def check_checkout(root):
    root=plain(root)
    for rel,expected in PINS.items():
        p=plain(root/rel)
        if git(p,'rev-parse','HEAD')!=expected or git(p,'status','--porcelain','--untracked-files=no'):
            raise ValueError('unexpected or changed upstream source: '+rel)
    for rel,expected in NOTICES.items():
        if git_blob(plain(root/rel))!=expected:
            raise ValueError('license notice differs from reviewed source: '+rel)
    return dict(PINS)


def mae(a,b):
    if a.shape!=b.shape:
        raise ValueError('comparison shape mismatch')
    return float(np.mean(np.abs(a.astype(np.float32)-b.astype(np.float32))))


def digest(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()



def sequence_review(bundle,manifest,output,source_kind='mechanical'):
    """Actual 30-second cyclic sequence, through the existing sequence adapter."""
    from ncnn_sequence import process_sequence
    from temporal_verify import analyze
    from review_contact_sheet import build as shot_review
    import math
    fps=30;seconds=30;w,h=640,360;count=fps*seconds
    output.mkdir()
    if source_kind=='mechanical':
        scene=MechanicalR2(w,h,seconds)
    elif source_kind=='rain-glass':
        from make_rain_glass_source import make
        from plate import PlateScene
        recipe=make(output/'native-source','diagnostic')
        scene=PlateScene(recipe,w,h,seconds)
    else:
        raise ValueError('unknown diagnostic source')
    if not np.array_equal(scene.frame(0),scene.frame(seconds)):
        raise ValueError('native source endpoint mismatch')
    with TemporaryDirectory(prefix='.opsis-rife-sequence-input-',dir=output) as temp:
        frames=Path(temp)/'frames';frames.mkdir()
        for i in range(count):
            rgb=cv.cvtColor(scene.frame(i/fps),cv.COLOR_BGR2RGB)
            Image.fromarray(rgb).save(frames/f'{i:08d}.png',compress_level=1)
        # Screen the native 30 FPS source BEFORE spending compute on 900 AI
        # calls. Preserve the native baseline even on rejection. No gate changed.
        baseline=output/'native-baseline.webm'
        subprocess.run(['ffmpeg','-v','error','-xerror','-nostdin','-n',
            '-framerate',str(fps),'-start_number','0','-i',str(frames/'%08d.png'),
            '-frames:v',str(count),'-an','-c:v','libvpx-vp9','-pix_fmt','yuv420p',
            '-crf','23','-b:v','0','-threads','2',str(baseline)],check=True,timeout=600)
        native_report=analyze(baseline,w,h,fps,seconds)
        (output/'native-temporal.json').write_text(json.dumps(native_report,indent=2)+'\n',encoding='utf-8')
        if native_report['technicalVerdict']!='PASS':
            raise ValueError('native source rejected before neural inference: '+str(native_report['failures']))
        media=output/'rife-sequence.webm'
        started=time.monotonic()
        report=process_sequence('rife',bundle,manifest,frames,media,fps,-1,end='loop',
                                deadline=1800,manifest_sha256=digest(manifest))
        elapsed=time.monotonic()-started
        entries=report['frameProvenance']
        if (len(entries)!=2*count or report['outputFps']!=60 or report['endpoint']!='loop'
                or report['sha256']!=digest(media) or report['gpuId']!=-1):
            raise ValueError('sequence receipt mismatch')
        for k,entry in enumerate(entries):
            i=k//2
            expected=[i,(i+1)%count] if k%2 else [i]
            provenance='AI-interpolated-midpoint' if k%2 else 'source-frame'
            if (entry['index']!=k or entry['sourceIndices']!=expected
                    or entry['provenance']!=provenance
                    or entry['sourceSHA256']!=[report['sourceSHA256'][q] for q in expected]):
                raise ValueError('sequence provenance mismatch')
        temporal=analyze(media,w,h,60,seconds)
        tp=output/'temporal.json'
        tp.write_text(json.dumps(temporal,indent=2)+'\n',encoding='utf-8')
        if temporal['mediaSHA256']!=report['sha256'] or temporal['metrics']['decodedFrames']!=2*count:
            raise ValueError('independent full decode mismatch')
        shot_review(media,tp,output/'shot-review.png')
        # Compare actual encoded AI frames against native truth at 30
        # distributed midpoint samples, including the cyclic closing pair.
        # Linear baseline is deliberately unencoded, so this is not a
        # codec-matched model-only quality comparison.
        picks=[round((count-1)*k/29) for k in range(30)]
        expr='+'.join(f'eq(n\\,{2*i+1})' for i in picks)
        raw=subprocess.check_output(['ffmpeg','-v','error','-xerror','-nostdin',
             '-threads','2','-i',str(media),'-vf','select='+expr,
             '-vsync','0','-pix_fmt','rgb24','-threads','1',
             '-f','rawvideo','pipe:1'],timeout=180)
        stride=w*h*3
        if len(raw)!=len(picks)*stride:raise ValueError('sample decode mismatch')
        rows=[]
        for k,i in enumerate(picks):
            actual=np.frombuffer(raw[k*stride:(k+1)*stride],np.uint8).reshape(h,w,3)
            a=cv.cvtColor(scene.frame(i/fps),cv.COLOR_BGR2RGB)
            b=cv.cvtColor(scene.frame(((i+1)%count)/fps),cv.COLOR_BGR2RGB)
            truth=cv.cvtColor(scene.frame((i+.5)/fps),cv.COLOR_BGR2RGB)
            linear=np.asarray(Image.blend(Image.fromarray(a),Image.fromarray(b),.5))
            rows.append({'sourceIndex':i,'outputIndex':2*i+1,'seconds':(i+.5)/fps,
                         'decodedRifeMAE':mae(actual,truth),'unencodedLinearMAE':mae(linear,truth)})
        result={'schema':1,'scope':'hosted CPU diagnostic; 640x360, not production FHD/UHD',
                'actualInference':True,'sourceKind':source_kind,'nativeBaselineSHA256':digest(baseline),
                'nativeBaselineTemporalVerdict':native_report['technicalVerdict'],'nativeInputFrames':count,'interpolatedFrames':count,
                'decodedFrames':temporal['metrics']['decodedFrames'],'outputFps':60,
                'durationSeconds':seconds,'elapsedSeconds':elapsed,'mediaSHA256':digest(media),
                'provenanceReceiptSHA256':digest(media.with_suffix('.json')),
                'temporalVerdict':temporal['technicalVerdict'],'temporalFailures':temporal['failures'],
                'lastPairSourceIndices':entries[-1]['sourceIndices'],
                'sampleScope':'decoded VP9 RIFE vs unencoded linear baseline, not codec matched',
                'samples':rows,'meanDecodedRifeMAE':sum(x['decodedRifeMAE'] for x in rows)/len(rows),
                'meanUnencodedLinearMAE':sum(x['unencodedLinearMAE'] for x in rows)/len(rows),
                'physicalGPUCertified':False,'physicalQualityCertified':False,
                'approved':False,'installerEligible':False}
        (output/'sequence-review.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    return result

def run(source,executable,model,output,sequence=False,sequence_source='mechanical'):
    if os.environ.get('OPSIS_CPU_ONLY')!='1':
        raise ValueError('explicit CPU-only diagnostic required')
    source,exe,model,output=map(plain,(source,executable,model,output))
    pins=check_checkout(source)
    model_report=verify_model(model)
    if not exe.is_file() or exe.name!='rife-ncnn-vulkan' or not os.access(exe,os.X_OK):
        raise ValueError('expected locally source-built Linux executable')
    if exe.stat().st_size>128*1024**2:
        raise ValueError('unexpected executable size')
    require_new_paths((output,));output.mkdir()
    with TemporaryDirectory(prefix='.opsis-rife-cpu-',dir=output) as temp:
        tmp=Path(temp);bundle=tmp/'bundle';bundle.mkdir()
        shutil.copy2(exe,bundle/exe.name)
        weight_dir=bundle/'rife-v4.6';weight_dir.mkdir()
        for name in ('flownet.bin','flownet.param'):
            shutil.copyfile(model/name,weight_dir/name)
        shutil.copyfile(model/'NCNN-LICENSE.txt',bundle/'LICENSE.txt')
        shutil.copyfile(model/'MODEL-LICENSE.txt',bundle/'MODEL-LICENSE.txt')
        for index,rel in enumerate(NOTICES):
            shutil.copyfile(source/rel,bundle/f'DEPENDENCY-{index}.txt')
        manifest=prepare(bundle,'rife',REVISION,exe.name,'rife-v4.6','rife-v4.6',
                         'MIT; bundled ncnn/libwebp/glslang notices retained',
                         'LICENSE.txt','MIT','MODEL-LICENSE.txt')
        # Explicit source-license review for this bounded internal diagnostic,
        # not permission to redistribute the executable or generalize to other bundles.
        manifest['licenseReviewed']=True
        manifest['reviewScope']='exact source-built CPU diagnostic only'
        manifest['sourcePins']=pins
        mp=tmp/'runtime-manifest.json'
        mp.write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
        verify_bundle(bundle,mp,'rife')
        shutil.copyfile(mp,output/'runtime-manifest.json')
        # Existing renderer supplies withheld native midpoint truth.
        cases=[(640,360,3.0),(640,360,12.25),(640,360,24.5),(1920,1080,7.0)]
        rows=[];scene=None;previous=None
        tile_w,tile_h=320,180
        sheet=Image.new('RGB',(5*tile_w+72,64+len(cases)*(tile_h+38)+12),'#171b24')
        draw=ImageDraw.Draw(sheet)
        draw.text((12,10),'OPSIS | RIFE 4.6 CPU | actual source-built model vs native midpoint',fill='white')
        draw.text((12,29),'Review diagnostic only - native reference is not an interpolated output',fill='#bbccdf')
        for col,label in enumerate(('Previous native','Linear blend','RIFE midpoint','Native reference','Next native')):
            draw.text((12+col*(tile_w+12),48),label,fill='white')
        for i,(w,h,t) in enumerate(cases):
            if previous!=(w,h):scene=MechanicalR2(w,h,30);previous=(w,h)
            # Adjacent 30 FPS source frames, withheld 60 FPS midpoint.
            a=Image.fromarray(cv.cvtColor(scene.frame(t),cv.COLOR_BGR2RGB))
            truth=Image.fromarray(cv.cvtColor(scene.frame(t+1/60),cv.COLOR_BGR2RGB))
            b=Image.fromarray(cv.cvtColor(scene.frame(t+1/30),cv.COLOR_BGR2RGB))
            if a.tobytes()==b.tobytes():raise ValueError('native endpoints identical')
            case=output/f'case-{i+1}';case.mkdir()
            p0,p1=case/'before.png',case/'after.png'
            a.save(p0);b.save(p1);truth.save(case/'native-reference.png')
            blend=Image.blend(a,b,.5);blend.save(case/'linear-blend.png')
            target=case/'rife.webp';start=time.monotonic()
            report=enhance('rife',bundle,mp,p0,target,second=p1,gpu=-1,timeout=240)
            elapsed=time.monotonic()-start
            with Image.open(target) as im:actual=im.convert('RGB')
            if actual.size!=(w,h) or actual.tobytes() in (a.tobytes(),b.tobytes()):
                raise ValueError('no distinct midpoint output')
            native=np.asarray(truth);baseline=mae(np.asarray(blend),native);neural=mae(np.asarray(actual),native)
            if not np.isfinite(neural):raise ValueError('nonfinite comparison')
            row={'width':w,'height':h,'startSeconds':t,'midpointSeconds':t+1/60,
                 'endSeconds':t+1/30,'secondsElapsed':elapsed,'linearMAE':baseline,
                 'rifeMAE':neural,'improvedOverLinear':neural<baseline,
                 'nativeReferenceSHA256':digest(case/'native-reference.png'),
                 'adapterReport':report,'actualOutputSHA256':digest(target)}
            if report['gpuId']!=-1 or report['outputSHA256']!=row['actualOutputSHA256'] or report['nativeFrame'] is not False:
                raise ValueError('adapter evidence mismatch')
            rows.append(row)
            y=64+i*(tile_h+38)
            draw.text((12,y),f'{w} x {h} | {t:g} s | linear MAE {baseline:.4f} | RIFE MAE {neural:.4f}',fill='white')
            for col,img in enumerate((a,blend,actual,truth,b)):
                sheet.paste(img.resize((tile_w,tile_h),Image.Resampling.LANCZOS),(12+col*(tile_w+12),y+18))
        sequence_result=sequence_review(bundle,mp,output/'sequence',sequence_source) if sequence else None
        verify_bundle(bundle,mp,'rife')
        check_checkout(source);verify_model(model)
    sheet_path=output/'midpoint-comparison.png';sheet.save(sheet_path)
    doc={'schema':1,'scope':'hosted source-built RIFE 4.6 CPU midpoint diagnostic',
         'sourcePins':pins,'modelSourceVerified':model_report['modelSourceVerified'],
         'binarySHA256':digest(exe),'runtimeManifestSHA256':digest(output/'runtime-manifest.json'),
         'actualInference':True,'explicitCPUId':-1,'nativeSourceFrames':len(rows)*3,
         'interpolatedFrames':len(rows),'improvedCases':sum(x['improvedOverLinear'] for x in rows),
         'cases':rows,'contactSheetSHA256':digest(sheet_path),'physicalGPUCertified':False,
         'physicalQualityCertified':False,'approved':False,'installerEligible':False,
         'sequenceReview':sequence_result}
    (output/'inference-review.json').write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8')
    return doc


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('source','executable','model','output'):p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--sequence',action='store_true',help='also execute actual bounded 30-second CPU loop')
    p.add_argument('--sequence-source',choices=('mechanical','rain-glass'),default='mechanical')
    a=p.parse_args();print(json.dumps(run(a.source,a.executable,a.model,a.output,a.sequence,a.sequence_source),indent=2))
