"""Read-only, non-executing review of existing local AI bundles before physical QA.

No downloads, GPU/ROCm/WSL enumeration, model inference, manifest edits or
license approval. The existing per-backend validators remain authoritative.
"""
import argparse,json,os,re,sys
from pathlib import Path
from workers import reviewed_bundle,Blocked,sha
from review_migration import plain

KINDS=('rife','realesrgan','ltx','sd')

def inspect(kind):
    if kind not in KINDS:raise ValueError('invalid bundle kind')
    try:
        root,manifest,pin,doc=reviewed_bundle(kind)
        root,manifest=plain(root),plain(manifest)
        if sha(manifest)!=pin:raise ValueError('manifest digest changed')
        if kind in ('rife','realesrgan'):
            from ncnn_backend import verify_bundle
            actual,exe,_=verify_bundle(root,manifest,kind)
        elif kind=='sd':
            from sd_cpp_backend import verify
            actual,exe,_=verify(root,manifest,pin)
        else:
            from model_manifest import verify_prepared
            actual=verify_prepared(root,manifest);exe=None
        if sha(manifest)!=pin or doc!=actual:raise ValueError('manifest changed during validation')
        if exe is not None:
            # Presence of a correct file is not proof of an executable's
            # platform or GPU binding; do not execute it during preflight.
            with exe.open('rb') as f:header=f.read(4)
            expected=b'MZ' if os.name=='nt' else b'\x7fELF'
            if not header.startswith(expected):raise Blocked('runtime executable does not match local OS format')
        if kind in ('rife','realesrgan'):
            gpu=doc.get('qaGpuId')
            if type(gpu) is not int or not 0<=gpu<=15 or '7900 gre' not in str(doc.get('qaGpuName','')).casefold():raise Blocked('explicit reviewed NCNN adapter mapping absent')
        if kind=='sd':
            if not re.fullmatch(r'vulkan(?:[0-9]|1[0-5])',str(doc.get('qaBackend',''))) or '7900 gre' not in str(doc.get('qaGpuName','')).casefold():raise Blocked('explicit reviewed diffusion adapter mapping absent')
        return {'kind':kind,'status':'PRECONDITIONS_MET','manifestSHA256':pin,'filesVerified':len(doc['files']),
                'sourceRevision':doc.get('sourceCommit'),'physicalInferenceVerified':False}
    except Blocked as e:return {'kind':kind,'status':'BLOCKED','reason':str(e)}
    except Exception as e:return {'kind':kind,'status':'FAIL','reason':str(e).replace(str(Path.home()),'<USER_HOME>')[:500]}

def run():
    return {'schema':1,'scope':'existing local bundle file/manifest checks only','jobs':[inspect(k) for k in KINDS],
            'actualInference':False,'physicalGPUCertified':False,'approved':False,'installerEligible':False}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--report',type=Path);a=p.parse_args()
    doc=run();data=json.dumps(doc,indent=2)
    if a.report:
        with a.report.open('x',encoding='utf-8') as f:f.write(data+'\n')
    print(data)
    sys.exit(0 if all(x['status']=='PRECONDITIONS_MET' for x in doc['jobs']) else 2)
