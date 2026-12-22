"""Actual official Real-ESRGAN source-built software-Vulkan diagnostic.

Internal review only. Explicit Mesa CPU-backed Vulkan, not physical GPU.
No release binary, installer admission or automatic GPU selection.
"""
import argparse,hashlib,json,os,re,shutil,subprocess,time
from pathlib import Path
from tempfile import TemporaryDirectory
import cv2 as cv
import numpy as np
from PIL import Image,ImageDraw
from asset_registry import git_blob
from ncnn_manifest import prepare
from ncnn_backend import verify_bundle,enhance
from reviewed_esrgan_model import verify
from review_migration import plain
from safe_runner import require_new_paths
from mechanical import MechanicalR2

REV='37026f49824c5cf84062e7c6a5dd71445dcf610f'
PINS={'.':REV,'src/ncnn':'6125c9f47cd14b589de0521350668cf9d3d37e3c',
      'src/libwebp':'8ea81561d2fdd382da60f57958741a7c23a18eb6',
      'src/ncnn/glslang':'4afd69177258d0636f78d2c4efb823ab6382a187',
      'src/ncnn/python/pybind11':'70a58c577eaf067748c2ec31bfd0b0a614cffba6'}
NOTICES={'LICENSE':'e8ea6d78d0c63ae4038b7169e5d029e67ce9673b',
         'src/ncnn/LICENSE.txt':'2eb0363c72e0a07c560ae22bc6cda8b9d57d7352',
         'src/libwebp/COPYING':'7a6f99547d4d6b4c5e6d5321acfaeba313e08de3',
         'src/libwebp/PATENTS':'caedf607e95ae4c3dc84d057fddcc301cd0e4863',
         'src/ncnn/glslang/LICENSE.txt':'5f58565dc451aa353323ff29ccd9e0d8219ced14'}

def check_checkout(root):
    root=plain(root)
    for rel,expected in PINS.items():
        p=plain(root/rel)
        def git(*args):
            return subprocess.check_output(['git','-C',str(p),*args],text=True,timeout=30).strip()
        if git('rev-parse','HEAD')!=expected or git('status','--porcelain','--untracked-files=no'):
            raise ValueError('source pin mismatch: '+rel)
    for rel,expected in NOTICES.items():
        if git_blob(plain(root/rel))!=expected:raise ValueError('notice pin mismatch: '+rel)
    return dict(PINS)

def software_device():
    if os.environ.get('OPSIS_CPU_ONLY')=='1':raise ValueError('software Vulkan must not override CPU-only guard')
    if os.environ.get('OPSIS_ESRGAN_SOFTWARE_REVIEW')!='1':raise ValueError('explicit software review required')
    paths=os.environ.get('VK_ICD_FILENAMES','')
    if ':' in paths or not paths.endswith('/lvp_icd.x86_64.json') or not Path(paths).is_file():
        raise ValueError('explicit Mesa software ICD required')
    if os.environ.get('VK_DRIVER_FILES') not in (None,'',paths):raise ValueError('conflicting Vulkan driver selection')
    info=subprocess.check_output(['vulkaninfo','--summary'],text=True,stderr=subprocess.STDOUT,timeout=60)
    if len(re.findall(r'(?m)^GPU\d+:',info))!=1 or 'PHYSICAL_DEVICE_TYPE_CPU' not in info or 'llvmpipe' not in info.lower():
        raise ValueError('software CPU-backed Vulkan device not independently established')
    return info

def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def mae(a,b):
    return float(np.mean(np.abs(np.asarray(a,np.float32)-np.asarray(b,np.float32))))

def run(source,exe,model,out):
    source,exe,model,out=map(plain,(source,exe,model,out))
    pins=check_checkout(source);model_doc=verify(model);device=software_device()
    if not exe.is_file() or exe.name!='realesrgan-ncnn-vulkan' or not os.access(exe,os.X_OK) or exe.stat().st_size>128*1024**2:
        raise ValueError('expected locally source-built executable')
    require_new_paths((out,));out.mkdir()
    (out/'vulkan-device.txt').write_text(device,encoding='utf-8')
    results=[]
    with TemporaryDirectory(prefix='.opsis-esrgan-',dir=out) as temp:
        p=Path(temp);bundle=p/'bundle';bundle.mkdir();models=bundle/'models';models.mkdir()
        shutil.copy2(exe,bundle/exe.name)
        for file in sorted(model.glob('realesr-animevideov3-*')):
            shutil.copyfile(file,models/file.name)
        shutil.copyfile(model/'NCNN-LICENSE.txt',bundle/'LICENSE.txt')
        shutil.copyfile(model/'MODEL-SOURCE-LICENSE.txt',bundle/'MODEL-LICENSE.txt')
        for i,rel in enumerate(NOTICES):
            shutil.copyfile(source/rel,bundle/f'DEPENDENCY-{i}.txt')
        manifest=prepare(bundle,'realesrgan',REV,exe.name,'realesr-animevideov3','models',
                         'MIT; dependencies retained','LICENSE.txt',
                         'Official model source BSD-3-Clause notice; internal source-reviewed diagnostic only','MODEL-LICENSE.txt')
        manifest.update(licenseReviewed=True,reviewScope='internal exact source-build diagnostic; not redistribution',sourcePins=pins)
        mp=p/'manifest.json';mp.write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
        verify_bundle(bundle,mp,'realesrgan')
        shutil.copyfile(mp,out/'runtime-manifest.json')
        cases=[(160,90,2,2.1),(160,90,3,7.3),(160,90,4,19.1),(480,270,4,11.7)]
        sheet=Image.new('RGB',(4*320+60,64+len(cases)*214),'#171b24');draw=ImageDraw.Draw(sheet)
        draw.text((12,10),'OPSIS | Real-ESRGAN AnimeVideo-v3 | actual software-Vulkan diagnostic',fill='white')
        for c,label in enumerate(('Low-resolution input','Bicubic baseline','Actual neural output','Native reference')):
            draw.text((12+c*332,42),label,fill='white')
        for i,(w,h,scale,t) in enumerate(cases):
            folder=out/f'case-{i+1}';folder.mkdir()
            truth=Image.fromarray(cv.cvtColor(MechanicalR2(w*scale,h*scale,30).frame(t),cv.COLOR_BGR2RGB))
            low=truth.resize((w,h),Image.Resampling.BOX)
            baseline=low.resize(truth.size,Image.Resampling.BICUBIC)
            inp=folder/'input.png';target=folder/'esrgan.webp'
            low.save(inp);truth.save(folder/'native-reference.png');baseline.save(folder/'bicubic.png')
            start=time.monotonic()
            report=enhance('realesrgan',bundle,mp,inp,target,scale=scale,gpu=0,timeout=600)
            elapsed=time.monotonic()-start
            with Image.open(target) as im:actual=im.convert('RGB')
            if actual.size!=truth.size or report['nativeFrame'] is not False or report['gpuId']!=0 or report['outputSHA256']!=digest(target) or actual.tobytes()==baseline.tobytes():
                raise ValueError('invalid or indistinguishable neural result')
            b,n=mae(baseline,truth),mae(actual,truth)
            results.append({'inputSize':[w,h],'outputSize':list(actual.size),'scale':scale,
                            'nativeReferenceSHA256':digest(folder/'native-reference.png'),
                            'bicubicMAE':b,'neuralMAE':n,'improvedOverBicubic':n<b,
                            'secondsElapsed':elapsed,'adapter':report})
            y=64+i*214
            draw.text((12,y),f'{w}x{h} x{scale} | bicubic MAE {b:.4f} | neural MAE {n:.4f}',fill='white')
            for c,im in enumerate((low,baseline,actual,truth)):
                sheet.paste(im.resize((320,180),Image.Resampling.LANCZOS),(12+c*332,y+18))
        verify_bundle(bundle,mp,'realesrgan');verify(model);check_checkout(source)
    sheet.save(out/'comparison.png')
    result={'schema':1,'scope':'hosted CPU-backed software Vulkan, internal review only',
            'modelSourceVerified':model_doc['modelSourceVerified'],'actualInference':True,
            'deviceIndex':0,'physicalGPUCertified':False,'physicalQualityCertified':False,
            'sourcePins':pins,'binarySHA256':digest(exe),'cases':results,
            'improvedCases':sum(x['improvedOverBicubic'] for x in results),
            'contactSheetSHA256':digest(out/'comparison.png'),'distributionRightsReviewed':False,
            'approved':False,'installerEligible':False}
    (out/'inference-review.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('source','exe','model','out'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args();print(json.dumps(run(a.source,a.exe,a.model,a.out),indent=2))
