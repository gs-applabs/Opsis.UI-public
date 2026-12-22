"""Single-run local QA orchestration. Result ZIP is created by the Windows launcher."""
import argparse, hashlib, importlib.util, json, os, shutil, subprocess, sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parent
ENGINE=HERE.parent
ROOT=ENGINE.parents[1]
sys.path.insert(0,str(ENGINE));sys.path.insert(0,str(HERE))
from safe_runner import bounded
from qa_policy import blocked_reason
import preflight

def write(path,data):path.write_text(json.dumps(data,indent=2,default=str),encoding='utf-8')
def blob(path):
    b=path.read_bytes()
    return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()

def validate_sources():
    doc=json.loads((HERE/'source-manifest.json').read_text(encoding='utf-8'))
    for rel,expected in doc['files'].items():
        p=ROOT/rel
        if not p.is_file() or p.is_symlink() or blob(p)!=expected:raise RuntimeError('source integrity mismatch: '+rel)
    return doc

def candidates():
    paths=os.environ.get('OPSIS_QA_PYTHONS','').split(os.pathsep)
    return list(dict.fromkeys([sys.executable]+[p for p in paths if p and Path(p).is_file()]))

def python_ok(p):
    cmd=[p,'-c','import numpy,cv2,scipy,PIL,wgpu,trimesh; print("CORE_OK")']
    try:r=subprocess.run(cmd,capture_output=True,text=True,timeout=60);return r.returncode==0 and 'CORE_OK' in r.stdout
    except (OSError,subprocess.TimeoutExpired):return False

def ffmpeg_paths():
    if shutil.which('ffmpeg') and shutil.which('ffprobe'):return
    paths=[ROOT/'ffmpeg'/'bin',Path.home()/'Downloads'/'ffmpeg'/'bin',Path('C:/ffmpeg/bin'),Path.home()/'scoop'/'apps'/'ffmpeg'/'current'/'bin']
    downloads=Path.home()/'Downloads'
    if downloads.is_dir():
        for d in list(downloads.glob('ffmpeg*'))+list(downloads.glob('OPSIS*')):
            paths.extend([d/'bin',d/'ffmpeg'/'bin',d/'tools'/'ffmpeg'/'bin'])
    for p in paths:
        if (p/'ffmpeg.exe').is_file() and (p/'ffprobe.exe').is_file():
            os.environ['PATH']=str(p)+os.pathsep+os.environ.get('PATH','');return

def orchestrate(out,quick=False,scope='all'):
    if scope not in ('all','cpu','amd'):raise ValueError('invalid QA scope')
    if scope=='amd' and os.environ.get('OPSIS_CPU_ONLY')=='1':raise ValueError('AMD QA cannot override CPU-only guard')
    cpu=scope!='amd';amd=scope!='cpu'
    out.mkdir(parents=True,exist_ok=True)
    source=validate_sources()
    work=ROOT/'QA-WORK'/out.name;work.mkdir(parents=True,exist_ok=False)
    media=work/'media';media.mkdir()
    report={'schema':1,'baseline':source['baseline'],'run':out.name,'approved':False,'installerEligible':False,'jobs':[],'scope':'physical hardware and diagnostic QA, not release approval','executionScope':scope,'scopeExclusionsAreNotPasses':True}
    def persist():write(out/'summary.json',report)
    def mark(name,status,detail):
        report['jobs'].append(dict(name=name,status=status,detail=detail));persist()
        print(name,status,detail,flush=True)
    def run(name,cmd,timeout,cpu=False):
        print('START',name,flush=True);start=time.perf_counter()
        log=out/(name+'.log')
        try:
            r=bounded([str(x) for x in cmd],ENGINE,log,timeout,cpu_only=cpu)
            status='PASS' if r.returncode==0 else ('BLOCKED' if r.returncode==2 and 'BLOCKED:' in r.stdout else 'FAIL')
            detail={'returnCode':r.returncode,'seconds':round(time.perf_counter()-start,3),'log':log.name}
            if status=='BLOCKED':detail['reason']=blocked_reason(r.stdout)
        except subprocess.TimeoutExpired:
            status='TIMEOUT';detail={'seconds':round(time.perf_counter()-start,3),'log':log.name}
        except Exception as e:
            status='FAIL';detail={'error':str(e),'log':log.name}
        mark(name,status,detail);return status
    persist()
    ffmpeg_paths()
    pys=candidates();core=next((p for p in pys if python_ok(p)),None)
    try:
        facts=preflight.gather(pys,ROOT)
        write(out/'preflight.json',json.loads(json.dumps(dict(preflight.evaluate(facts),facts=facts)).replace(json.dumps(str(Path.home()))[1:-1],'<USER_HOME>')))
    except Exception as e:write(out/'preflight.json',dict(error=str(e),certifiesNothing=True))
    for j,p in enumerate(pys):
        run(f'python-candidate-{j}',[p,'-c','import sys,struct,importlib.util; print(sys.version); print(struct.calcsize("P")*8); print({n:bool(importlib.util.find_spec(n)) for n in ("numpy","cv2","scipy","PIL","wgpu","trimesh","torch")})'],60,True)
    if core is None:
        # Only isolated environment; no global installs. Prefer supported wheel ABI.
        def supported(p):
            try:return subprocess.check_output([p,'-c','import sys; print(sys.version_info[:2] in ((3,11),(3,12),(3,13)))'],text=True,timeout=20).strip()=='True'
            except Exception:return False
        base=next((p for p in pys if supported(p)),None)
        if base:
            v=work/'core-venv'
            if run('core-venv',[base,'-m','venv','--copies',v],300,True)=='PASS':
                p=v/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
                deps=['numpy==2.2.6','opencv-python-headless==4.12.0.88','scipy==1.15.3','pillow==11.2.1','wgpu==0.33.0','trimesh==4.6.10','safetensors==0.5.3']
                if run('core-dependencies',[p,'-m','pip','--isolated','--disable-pip-version-check','install','--no-input','--only-binary=:all:','--index-url','https://pypi.org/simple',*deps],1800,True)=='PASS' and python_ok(str(p)):core=str(p)
        if not core:mark('core-runtime','BLOCKED','No compatible core environment or isolated wheel installation failed')
    if core:
        run('core-versions',[core,'-c','import sys,numpy,cv2,scipy,PIL,wgpu,trimesh;print(sys.version);print(numpy.__version__,cv2.__version__,scipy.__version__,PIL.__version__,wgpu.__version__,trimesh.__version__)'],60,True)
        tests=['test_r117_modern_limits','test_r124_sd_cpp','test_r125_detail','test_r126_denoise','test_r127_reuse','test_r128_cache','test_r129_policy','test_r131_motion_fields','test_r132_motion_layer','test_r132_plate_motion','test_r35_composite','test_r134_temporal','test_r134_qa','test_r134_motion_period']
        for t in tests:
            if not cpu:mark(t,'NOT_RUN','scope: AMD only');continue
            if (ENGINE/(t+'.py')).is_file():run(t,[core,'-m','unittest','-v',t],300,True)
            else:mark(t,'BLOCKED','test source missing')
        # Separate processes; failures do not skip subsequent jobs.
        for job,timeout in [('compute',180),('vulkan',600),('vulkan4k',900),('amf',1800)]:
            if not amd:mark(job,'NOT_RUN','scope: CPU only');continue
            if quick and job in ('vulkan4k','amf'):mark(job,'NOT_RUN','quick mode');continue
            run(job,[core,HERE/'workers.py',job,out,media],timeout,False)
        for job in ('realesrgan','rife','sd'):
            if not amd:mark(job,'NOT_RUN','scope: CPU only');continue
            if quick:mark(job,'NOT_RUN','quick mode')
            else:run(job,[core,HERE/'workers.py',job,out,media],2000)
        for w,d in [(1920,30),(1920,60),(3840,30),(3840,60)]:
            name=f'plate-{w}-{d}'
            if not cpu:mark(name,'NOT_RUN','scope: AMD only');continue
            if quick:mark(name,'NOT_RUN','quick mode');continue
            run(name,[core,HERE/'workers.py',name,out,media],7200 if w==3840 else 3600,True)
    # Try existing native ROCm PyTorch environments without changing drivers.
    ai=None;ai_reasons=[]
    def why():
        r=report['jobs'][-1];d=r['detail']
        ai_reasons.append(r['name']+': '+str(d.get('reason') or d.get('error') or r['status']) if isinstance(d,dict) else r['name']+': '+str(d))
    for j,p in enumerate(pys) if amd else []:
        if run(f'rocm-native-{j}',[p,HERE/'ai_worker.py','probe',out/f'rocm-native-{j}.json',media,work],180)=='PASS':
            ai=('native',p);break
        why()
    if amd and ai is None and os.name=='nt' and shutil.which('wsl.exe'):
        def wp(d,p):
            return subprocess.check_output(['wsl.exe','-d',d,'--exec','wslpath','-a','-u',str(p)],text=True,timeout=30).strip()
        distros=[]
        try:
            raw=subprocess.check_output(['wsl.exe','--list','--quiet'],timeout=90)
            s=raw.decode('utf-16-le',errors='replace') if b'\x00' in raw else raw.decode('utf-8',errors='replace')
            distros=[x.strip('\ufeff\x00 \r\n') for x in s.splitlines() if x.strip('\ufeff\x00 \r\n') and 'docker-desktop' not in x.casefold()]
            if not distros:mark('wsl-discovery','BLOCKED',{'reason':'WSL_NO_DISTRIBUTION: no existing distribution; none is installed by QA'});why()
        except subprocess.TimeoutExpired:mark('wsl-discovery','BLOCKED',{'reason':'WSL_LIST_TIMEOUT: wsl.exe --list did not answer within 90 s'});why()
        except (OSError,subprocess.CalledProcessError) as e:mark('wsl-discovery','BLOCKED',{'reason':'WSL_LIST_FAILED: '+type(e).__name__});why()
        # One unresponsive distribution must not hide the others.
        for j,d in enumerate(distros):
            try:
                prefix=['wsl.exe','-d',d,'--exec','timeout','--kill-after=30s']
                script=wp(d,HERE/'ai_worker.py');o=wp(d,out);m=wp(d,media);w=wp(d,work)
                py='python3'
                if run(f'rocm-wsl-{j}',prefix+['150s',py,'-u',script,'probe',o+f'/rocm-wsl-{j}.json',m,w],210)=='PASS':
                    ai=('wsl',prefix,script,o,m,w,py);break
                why()
                prep=wp(d,HERE/'wsl_prepare.py')
                if run(f'rocm-wsl-prepare-{j}',prefix+['3900s','python3','-u',prep,o+f'/rocm-wsl-prepare-{j}.json'],4000)=='PASS':
                    prepared=json.loads((out/f'rocm-wsl-prepare-{j}.json').read_text(encoding='utf-8'))
                    py=prepared.get('privatePython','')
                    if not py.startswith('/') or not py.endswith('/bin/python'):raise RuntimeError('invalid private WSL interpreter')
                    if run(f'rocm-wsl-prepared-{j}',prefix+['150s','env','LD_LIBRARY_PATH=/opt/rocm/lib',py,'-u',script,'probe',o+f'/rocm-wsl-prepared-{j}.json',m,w],210)=='PASS':
                        ai=('wsl',prefix,script,o,m,w,py);break
                why()
            except subprocess.TimeoutExpired:mark(f'wsl-distro-{j}','BLOCKED',{'reason':'WSL_PATH_TIMEOUT: distribution did not answer'});why()
            except Exception as e:mark(f'wsl-distro-{j}','BLOCKED',{'reason':'WSL_ERROR: '+str(e)[:400]});why()
    if not core:
        for name in ('compute','vulkan','vulkan4k','amf','realesrgan','rife','sd','plate-1920-30','plate-1920-60','plate-3840-30','plate-3840-60'):
            included=cpu if name.startswith('plate-') else amd
            mark(name,'BLOCKED' if included else 'NOT_RUN','No compatible core environment' if included else 'scope: excluded')
    if not amd:mark('wan-inference','NOT_RUN','scope: CPU only')
    elif ai is None:mark('wan-inference','BLOCKED',{'reason':'No existing ROCm PyTorch runtime passed an actual GPU operation; no driver/WSL installation','probes':ai_reasons})
    elif quick:mark('wan-inference','NOT_RUN','quick mode')
    elif ai[0]=='native':run('wan-inference',[ai[1],HERE/'ai_worker.py','wan',out,media,work],10800)
    else:
        _,prefix,script,o,m,w,py=ai
        run('wan-inference',prefix+['10800s','env','LD_LIBRARY_PATH=/opt/rocm/lib',py,'-u',script,'wan',o,m,w],10900)
    mark('hummingbird-i2v','BLOCKED' if amd else 'NOT_RUN','No independently reviewed compatible Hummingbird runtime/checkpoint bundle included; Wan is separate T2V test' if amd else 'scope: CPU only')
    if not amd:mark('ltx-i2v','NOT_RUN','scope: CPU only')
    elif ai is None:mark('ltx-i2v','BLOCKED','No verified ROCm GPU runtime')
    elif quick:mark('ltx-i2v','NOT_RUN','quick mode')
    elif ai[0]=='native':run('ltx-i2v',[ai[1],HERE/'ai_worker.py','ltx',out,media,work],7200)
    else:
        _,prefix,script,o,m,w,py=ai
        run('ltx-i2v',prefix+['7200s','env','LD_LIBRARY_PATH=/opt/rocm/lib',py,'-u',script,'ltx',o,m,w],7300)
    # Encode actual neural frames, when present, as a small diagnostic video.
    if (media/'wan-frames'/'0016.png').is_file() and shutil.which('ffmpeg') and shutil.which('ffprobe'):
        p=media/'wan-short.webm'
        if run('wan-webm',[shutil.which('ffmpeg'),'-v','error','-n','-framerate','16','-i',media/'wan-frames'/'%04d.png','-c:v','libvpx-vp9','-pix_fmt','yuv420p',p],180)=='PASS':
            run('wan-decode',[shutil.which('ffmpeg'),'-v','error','-xerror','-i',p,'-f','null','-'],180)
    # Keep full videos outside the returned archive if they would make it too large.
    evidence=out/'media-evidence';evidence.mkdir()
    files=[p for p in media.rglob('*') if p.is_file() and not p.is_symlink() and (p.suffix.lower() in ('.webm','.webp') or p.parent.name=='wan-frames')]
    files.sort(key=lambda p:(0 if 'wan' in p.name or p.parent.name=='wan-frames' else 1,p.stat().st_size))
    remaining=96*1024**2
    included=[]
    for p in files:
        if p.stat().st_size>remaining:continue
        rel=p.relative_to(media);dest=evidence/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)
        remaining-=p.stat().st_size;included.append(rel.as_posix())
    report['mediaIncluded']=included;report['fullMediaDirectory']='QA-WORK/'+out.name+'/media'
    report['counts']={s:sum(j['status']==s for j in report['jobs']) for s in ('PASS','FAIL','BLOCKED','TIMEOUT','NOT_RUN')}
    report['blockedReasons']={j['name']:j['detail'].get('reason') if isinstance(j['detail'],dict) else j['detail'] for j in report['jobs'] if j['status']=='BLOCKED'}
    persist()
    # Redact user's home path from logs; do not collect environment, tokens, unrelated files or model weights.
    for p in out.glob('*.log'):
        try:
            if p.stat().st_size>8*1024**2:
                with p.open('rb') as f:f.seek(-8*1024**2,2);s='[Log truncated to last 8 MiB]\n'+f.read().decode('utf-8',errors='replace')
            else:s=p.read_text(encoding='utf-8',errors='replace')
            p.write_text(s.replace(str(Path.home()),'<USER_HOME>'),encoding='utf-8')
        except OSError:pass
    # A deliberate scope exclusion is never a PASS, but must not fail the selected scope.
    selected=[j for j in report['jobs'] if not (j['status']=='NOT_RUN' and isinstance(j['detail'],str) and j['detail'].startswith('scope:'))]
    return 0 if selected and all(j['status']=='PASS' for j in selected) else 2

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--quick',action='store_true');p.add_argument('--scope',choices=('all','cpu','amd'),default='all');a=p.parse_args()
    try:sys.exit(orchestrate(a.out.resolve(),a.quick,a.scope))
    except Exception as e:
        a.out.mkdir(parents=True,exist_ok=True)
        write(a.out/'fatal.json',dict(error=str(e),approved=False))
        print('FATAL:',e,flush=True);sys.exit(1)
