"""GPU-only neural smoke and pinned public Wan T2V research inference."""
import hashlib, importlib.util, json, os, shutil, subprocess, sys, time
from pathlib import Path
ENGINE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ENGINE));sys.path.insert(0,str(Path(__file__).resolve().parent))
from qa_policy import WAN_MIN_AVAILABLE_RAM,WAN_MIN_FREE_VRAM,WAN_MIN_FREE_DISK,wan_host_reasons
GIB=1024**3
MODEL='Wan-AI/Wan2.1-T2V-1.3B-Diffusers'
REVISION='0fad780a534b6463e45facd96134c9f345acfa5b'
class Blocked(RuntimeError):pass

def save(path,data):
    path.write_text(json.dumps(data,indent=2,default=str),encoding='utf-8')
def digest(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()
def gpu():
    if os.environ.get('OPSIS_CPU_ONLY')=='1':raise Blocked('CPU-only mode set')
    try:import torch
    except ImportError as e:raise Blocked('PyTorch missing') from e
    from ai_gpu_selection import probe_torch_device
    names=[torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())] if torch.cuda.is_available() else []
    matches=[i for i,n in enumerate(names) if '7900 gre' in n.casefold()]
    if len(matches)!=1:raise Blocked('RX 7900 GRE not uniquely available in PyTorch: '+str(names))
    i=matches[0];info=probe_torch_device(torch,i,names[i])
    if not info.get('gpuAvailable') or info.get('gpuBackend')!='rocm':raise Blocked('ROCm PyTorch unavailable: '+str(info))
    return torch,i,info
def probe(out):
    torch,i,info=gpu()
    with torch.cuda.device(i):
        torch.cuda.reset_peak_memory_stats(i)
        x=torch.arange(1024,dtype=torch.float32,device=f'cuda:{i}').reshape(32,32)/1024
        y=x@x
        torch.cuda.synchronize(i)
        ref=x.cpu()@x.cpu()
        torch.testing.assert_close(y.cpu(),ref,rtol=1e-4,atol=1e-4)
        peak=int(torch.cuda.max_memory_allocated(i))
    save(out,dict(info,torchVersion=torch.__version__,actualGPUOperation=True,allocatorPeakBytes=peak,modelInference=False))
def need_deps(work):
    names=('diffusers','transformers','accelerate','huggingface_hub','safetensors','sentencepiece','PIL','numpy')
    if all(importlib.util.find_spec(n) is not None for n in names):return None
    if sys.prefix!=sys.base_prefix and importlib.util.find_spec('torch') is not None:
        missing=[n for n in names if importlib.util.find_spec(n) is None]
        # --system-site-packages exposes the base installation, not this virtual environment's torch.
        raise Blocked('torch lives in a virtual environment lacking '+', '.join(missing)+'; it cannot be inherited and is not modified')
    if sys.version_info[:2]>(3,13):raise Blocked('missing AI dependencies; pinned QA wheels require Python <=3.13 or an existing compatible environment')
    v=(Path.home()/'.opsis-qa-r133b'/'wan-venv') if os.name!='nt' else work/'ai-venv'
    v.parent.mkdir(parents=True,exist_ok=True)
    py=v/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    if not py.exists():subprocess.run([sys.executable,'-m','venv','--system-site-packages',str(v)],check=True,timeout=300)
    # No system or driver changes; PyTorch remains the existing verified runtime.
    subprocess.run([str(py),'-m','pip','--isolated','--disable-pip-version-check','install','--no-input','--only-binary=:all:','--index-url','https://pypi.org/simple','diffusers==0.33.1','transformers==4.51.3','accelerate==1.6.0','huggingface-hub==0.30.2','safetensors==0.5.3','sentencepiece==0.2.0','protobuf==5.29.4','pillow==11.2.1'],check=True,timeout=1800)
    return py
def wan_admission(work):
    """Host guards checked before any dependency download, and again after the GPU probe."""
    from resource_guard import available_ram
    reasons=wan_host_reasons(available_ram(),shutil.disk_usage(work).free,(work/'wan-model').exists())
    if reasons:raise Blocked('; '.join(reasons))
def wan(out,media,work):
    torch,i,info=gpu()
    from resource_guard import available_ram
    if (available_ram() or 0)<WAN_MIN_AVAILABLE_RAM:raise Blocked('need at least 20 GiB available RAM for this 28.9 GB snapshot smoke; no OOM stress attempted')
    if (info.get('freeVRAMBytes') or 0)<WAN_MIN_FREE_VRAM or not info.get('bf16'):raise Blocked('need 8 GiB free VRAM and BF16 capability')
    cache=work/'wan-model'
    if not cache.exists() and shutil.disk_usage(work).free<WAN_MIN_FREE_DISK:raise Blocked('need 40 GiB free disk for pinned Wan snapshot')
    # Only public file acquisition; inference runs offline. No credentials or remote code.
    os.environ['HF_HUB_DISABLE_IMPLICIT_TOKEN']='1'
    os.environ['HF_HUB_DISABLE_TELEMETRY']='1'
    os.environ['HF_HUB_DISABLE_XET']='1'
    from huggingface_hub import HfApi,snapshot_download
    from safetensors import safe_open
    from diffusers import WanPipeline,AutoencoderKLWan
    import numpy as np
    if shutil.disk_usage(work).free<3*GIB:raise Blocked('insufficient disk headroom')
    metadata=HfApi().model_info(MODEL,revision=REVISION,files_metadata=True,token=False)
    if metadata.sha!=REVISION:raise RuntimeError('model revision mismatch')
    card=metadata.card_data
    if getattr(card,'license',None)!='apache-2.0':raise Blocked('model license metadata differs from reviewed Apache-2.0')
    allowed={'scheduler','text_encoder','tokenizer','transformer','vae'}
    def usable(name):
        p=Path(name)
        return name in ('model_index.json','README.md','LICENSE','LICENSE.txt') or (len(p.parts)>=2 and p.parts[0] in allowed and p.suffix.lower() in ('.json','.safetensors','.model','.txt','.vocab','.merges'))
    files=[f for f in metadata.siblings if usable(f.rfilename)]
    if not files or not any(f.rfilename.endswith('.safetensors') for f in files):raise RuntimeError('missing safe weights')
    remaining=sum(int(f.size or 0) for f in files if not (cache/f.rfilename).is_file())
    if shutil.disk_usage(work).free<remaining+5*GIB:raise Blocked('not enough disk for remaining model files')
    snapshot_download(MODEL,revision=REVISION,local_dir=str(cache),allow_patterns=[f.rfilename for f in files],token=False,max_workers=2)
    manifest={}
    for f in files:
        p=cache/f.rfilename
        if p.is_symlink() or not p.is_file():raise RuntimeError('unexpected model file')
        h=digest(p)
        if f.size is not None and p.stat().st_size!=f.size:raise RuntimeError('model size mismatch')
        if f.rfilename.endswith('.safetensors'):
            lfs=f.lfs
            expected=getattr(lfs,'sha256',None) if lfs is not None else None
            if not expected or h!=expected:raise RuntimeError('model LFS SHA256 mismatch')
            with safe_open(str(p),framework='pt',device='cpu') as sf:
                if not sf.keys():raise RuntimeError('empty weight shard')
        manifest[f.rfilename]={'sha256':h,'bytes':p.stat().st_size}
    idx=json.loads((cache/'model_index.json').read_text(encoding='utf-8'))
    if idx.get('_class_name')!='WanPipeline':raise RuntimeError('unexpected model class')
    for key,value in idx.items():
        if not key.startswith('_') and isinstance(value,list) and value[0] not in ('diffusers','transformers',None):raise RuntimeError('unexpected component library')
    # Refuse extra code and unsafe weight files in the snapshot used for loading.
    for p in cache.rglob('*'):
        if '.cache' in p.relative_to(cache).parts:continue
        if p.is_symlink() or (p.is_file() and p.relative_to(cache).as_posix() not in manifest):raise RuntimeError('unreviewed model file')
    save(out/'wan-model-manifest.json',dict(model=MODEL,revision=REVISION,license='Apache-2.0',files=manifest,approved=False))
    os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
    width,height,frames,steps=448,256,17,20
    seen=[]
    def on_step(pipe,step,timestep,kwargs):
        latent=kwargs['latents']
        if latent.device.type!='cuda' or latent.device.index!=i:raise RuntimeError('denoising not on selected GPU')
        seen.append(step)
        return kwargs
    t=time.perf_counter()
    with torch.cuda.device(i):
        torch.cuda.reset_peak_memory_stats(i)
        vae=AutoencoderKLWan.from_pretrained(str(cache),subfolder='vae',torch_dtype=torch.float32,local_files_only=True,use_safetensors=True)
        pipe=WanPipeline.from_pretrained(str(cache),vae=vae,torch_dtype=torch.bfloat16,local_files_only=True,use_safetensors=True)
        pipe.enable_model_cpu_offload(gpu_id=i)
        result=pipe(prompt='Photorealistic rocky seashore, gently moving waves, drifting clouds, fixed camera, natural daylight, documentary photography',negative_prompt='cartoon, text, logo, flicker, warped rocks',height=height,width=width,num_frames=frames,num_inference_steps=steps,guidance_scale=5.0,generator=torch.Generator(device='cpu').manual_seed(42),output_type='np',callback_on_step_end=on_step).frames[0]
        torch.cuda.synchronize(i)
        peak=int(torch.cuda.max_memory_allocated(i));reserved=int(torch.cuda.max_memory_reserved(i))
    if len(seen)!=steps or len(result)!=frames:raise RuntimeError('inference step/frame count mismatch')
    from PIL import Image
    arr=np.asarray(result)
    if arr.shape!=(frames,height,width,3) or not np.isfinite(arr).all():raise RuntimeError('invalid native video tensor')
    if arr.dtype!=np.uint8:arr=np.rint(np.clip(arr,0,1)*255).astype(np.uint8)
    if np.array_equal(arr[0],arr[-1]) or not arr.any():raise RuntimeError('no generated motion')
    folder=media/'wan-frames';folder.mkdir(exist_ok=False)
    hashes=[]
    for j,f in enumerate(arr):
        p=folder/f'{j:04d}.png';Image.fromarray(f).save(p);hashes.append(digest(p))
    save(out/'wan-inference.json',dict(model=MODEL,revision=REVISION,gpu=info,actualGPUModelInference=True,nativeWidth=width,nativeHeight=height,nativeFrames=frames,nativeFps=16,steps=steps,denoiseGPUCallbacks=len(seen),allocatorPeakBytes=peak,allocatorReservedPeakBytes=reserved,elapsedSeconds=time.perf_counter()-t,frameHashes=hashes,approved=False,installerEligible=False,seamlessLoopCertified=False,scope='short T2V smoke, not Hummingbird or I2V certification'))


def ltx(out,media,work):
    torch,i,info=gpu()
    from workers import reviewed_bundle,Blocked as BundleBlocked
    try:root,manifest,pin,doc=reviewed_bundle('ltx')
    except BundleBlocked as e:raise Blocked(str(e)) from e
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):raise Blocked('LTX runtime also needs ffmpeg/ffprobe')
    from offline_ai import generate
    from PIL import Image,ImageDraw
    p=media/'ltx-input.png'
    a=Image.new('RGB',(448,256),(100,150,210));draw=ImageDraw.Draw(a);draw.rectangle((0,160,447,255),fill=(45,100,130));draw.ellipse((140,100,210,170),fill=(230,220,150));a.save(p)
    with torch.cuda.device(i):
        torch.cuda.reset_peak_memory_stats(i)
        result=generate(root,manifest,p,'A fixed view of a calm sea with gentle moving waves and clouds',media/'ltx-short.webm',width=448,height=256,frames=17,fps=16,steps=12,gpu_index=i,expected_gpu_name=info['gpuName'],expected_manifest_sha256=pin)
        torch.cuda.synchronize(i)
        peak=int(torch.cuda.max_memory_allocated(i))
    save(out/'ltx-actual-inference.json',dict(result,allocatorPeakBytes=peak,modelManifestSHA256=pin,scope='reviewed local LTX model, synthetic input, short inference only'))

if __name__=='__main__':
    mode=sys.argv[1];out=Path(sys.argv[2]);media=Path(sys.argv[3]);work=Path(sys.argv[4])
    try:
        if mode=='probe':probe(out)
        elif mode in ('wan','ltx'):
            gpu()
            if mode=='wan':wan_admission(work)
            if mode=='ltx':
                from workers import reviewed_bundle,Blocked as BundleBlocked
                try:reviewed_bundle('ltx')
                except BundleBlocked as e:raise Blocked(str(e)) from e
            if '--isolated' not in sys.argv:
                p=need_deps(work)
                if p is not None:
                    sys.exit(subprocess.run([str(p),'-u',__file__,mode,str(out),str(media),str(work),'--isolated'],timeout=10800).returncode)
            (wan if mode=='wan' else ltx)(out,media,work)
        else:raise ValueError('unknown AI worker')
    except Blocked as e:
        print('BLOCKED:',e,flush=True);sys.exit(2)
