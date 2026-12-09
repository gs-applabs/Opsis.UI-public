"""Actual R133 QA workers. No installation, no approval, no GPU fallback."""
import hashlib, json, os, shutil, subprocess, sys, time
from pathlib import Path
ENGINE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ENGINE))
TARGET='7900 GRE'
GIB=1024**3
sys.path.insert(0,str(Path(__file__).resolve().parent))
from qa_policy import fixture_reasons

class Blocked(RuntimeError):pass

def sha(path):
    with open(path,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(out,name,data):
    (out/name).write_text(json.dumps(data,indent=2,default=str),encoding='utf-8')
def select_adapter():
    if os.environ.get('OPSIS_CPU_ONLY')=='1':raise Blocked('CPU-only mode set')
    try:import wgpu
    except ImportError as e:raise Blocked('wgpu not installed') from e
    adapters=[a for a in wgpu.gpu.enumerate_adapters_sync() if str(a.info.get('backend_type','')).lower()=='vulkan' and str(a.info.get('adapter_type','')).lower() in ('discretegpu','integratedgpu')]
    matches=[i for i,a in enumerate(adapters) if TARGET.lower() in ' '.join(str(v) for v in a.info.values()).lower()]
    if len(matches)!=1:raise Blocked('RX 7900 GRE Vulkan selection not unique: '+str([dict(a.info) for a in adapters]))
    return wgpu,adapters,matches[0]

def vulkan_compute(out):
    import numpy as np
    wgpu,adapters,i=select_adapter();adapter=adapters[i]
    device=adapter.request_device_sync();buf=None
    try:
        values=np.arange(64,dtype=np.uint32)
        buf=device.create_buffer_with_data(data=values,usage=wgpu.BufferUsage.STORAGE|wgpu.BufferUsage.COPY_SRC)
        shader=device.create_shader_module(code='@group(0) @binding(0) var<storage, read_write> a: array<u32>; @compute @workgroup_size(64) fn main(@builtin(global_invocation_id) id:vec3<u32>){ a[id.x]=a[id.x]*2u+3u; }')
        pipeline=device.create_compute_pipeline(layout='auto',compute={'module':shader,'entry_point':'main'})
        group=device.create_bind_group(layout=pipeline.get_bind_group_layout(0),entries=[{'binding':0,'resource':{'buffer':buf,'offset':0,'size':values.nbytes}}])
        enc=device.create_command_encoder();cp=enc.begin_compute_pass();cp.set_pipeline(pipeline);cp.set_bind_group(0,group);cp.dispatch_workgroups(1);cp.end()
        device.queue.submit([enc.finish()])
        result=np.frombuffer(device.queue.read_buffer(buf),dtype=np.uint32).copy()
        np.testing.assert_array_equal(result,values*2+3)
        save(out,'vulkan-compute.json',{'adapter':dict(adapter.info),'selectedIndex':i,'wgpu':wgpu.__version__,'actualCompute':True,'elements':64,'sha256':hashlib.sha256(result.tobytes()).hexdigest()})
    finally:
        if buf is not None:buf.destroy()
        device.destroy()

def vulkan_render(out,large=False):
    import numpy as np, cv2 as cv
    from pbr_scene import Material,PBRScene
    from test_r35_composite import layer
    from renderer_dispatch import render_scene
    from vulkan_reuse import VulkanSession
    wgpu,adapters,i=select_adapter();w,h=(3840,2160) if large else (128,96)
    s=PBRScene(w,h,w*.6,light=(1,0,-1),shadow_size=128)
    tex=np.tile(np.array([.25,.55,.75]),(8,8,1))
    layer(s,4,Material(unlit=True,base_texture=tex),size=1.4)
    layer(s,2,Material(unlit=True,base_color=(1,0,0),alpha_mode='BLEND',opacity=.4),size=.6)
    bg=np.full((h,w,3),23,np.uint8);reports=[]
    variants=[(False,'per-pixel')] if large else [(False,'planar'),(False,'planar'),(True,'planar'),(False,'per-pixel'),(True,'planar')]
    with VulkanSession('hardware',i,cache_mib=32,smart_admission=True,reuse_pipelines=True) as session:
        for j,(coat,mode) in enumerate(variants):
            if j==2:s.meshes[0][0][:,0]+=.05
            opts=dict(transparency=mode,capacity=4,enable_scalar_clearcoat=coat)
            start=time.perf_counter();a,z,base=render_scene(s,bg,'vulkan-hardware',i,**opts);baseline=time.perf_counter()-start
            start=time.perf_counter();b,d,report=render_scene(s,bg,'vulkan-hardware',i,session=session,reuse_materials=True,**opts);elapsed=time.perf_counter()-start
            np.testing.assert_array_equal(a,b);np.testing.assert_array_equal(z,d)
            if np.array_equal(a,bg) or not np.isfinite(z).any():raise RuntimeError('empty render')
            reports.append({'variant':opts,'baselineSeconds':baseline,'cachedSeconds':elapsed,'exactColorDepth':True,'report':report})
            if not cv.imwrite(str(out/('vulkan-4k.webp' if large else f'vulkan-{j}.webp')),b):raise RuntimeError('preview write')
        if session.device_requests!=1:raise RuntimeError('device not reused')
        if not large and session.pipelines.hits<=0:raise RuntimeError('pipeline cache not exercised')
    save(out,'vulkan-4k.json' if large else 'vulkan-parity.json',{'adapter':dict(adapters[i].info),'width':w,'height':h,'reports':reports,'physicalVRAMMeasured':False,'scope':'actual bounded Vulkan subset, not feature parity'})

def media_report(path,w,h,fps,n,codec):
    ffprobe=shutil.which('ffprobe');ffmpeg=shutil.which('ffmpeg')
    if not ffprobe or not ffmpeg:raise Blocked('ffmpeg and ffprobe required')
    d=json.loads(subprocess.check_output([ffprobe,'-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=codec_name,width,height,r_frame_rate,nb_read_frames:format=duration','-of','json',str(path)],timeout=1800))
    s=d['streams'][0]
    if (s['codec_name'],s['width'],s['height'],s['r_frame_rate'],int(s['nb_read_frames']))!=(codec,w,h,f'{fps}/1',n):raise RuntimeError('media contract mismatch: '+str(d))
    if abs(float(d['format']['duration'])-n/fps)>.03:raise RuntimeError('duration mismatch')
    subprocess.run([ffmpeg,'-v','error','-xerror','-threads','2','-i',str(path),'-f','null','-'],check=True,timeout=1800)
    pts=json.loads(subprocess.check_output([ffprobe,'-v','error','-select_streams','v:0','-show_frames','-show_entries','frame=best_effort_timestamp_time','-of','json',str(path)],timeout=1800))
    from quality import cadence
    d['cadence']=cadence([float(x['best_effort_timestamp_time']) for x in pts['frames']],fps,n)
    d.update(sha256=sha(path),bytes=path.stat().st_size,approved=False,installerEligible=False)
    return d

def amf(out,media):
    ffmpeg=shutil.which('ffmpeg')
    if not ffmpeg or not shutil.which('ffprobe'):raise Blocked('ffmpeg/ffprobe missing')
    enc=subprocess.check_output([ffmpeg,'-hide_banner','-encoders'],stderr=subprocess.STDOUT,text=True,timeout=30)
    if 'av1_amf' not in enc:raise Blocked('AV1 AMF encoder absent from FFmpeg')
    # Do not call this exact-adapter certification: the default AMF adapter is not pinned here.
    p=media/'amf-4k60-30s.webm'
    subprocess.run([ffmpeg,'-hide_banner','-loglevel','error','-n','-f','lavfi','-i','testsrc2=size=3840x2160:rate=60','-t','30','-an','-c:v','av1_amf','-b:v','10M',str(p)],check=True,timeout=1800)
    report=media_report(p,3840,2160,60,1800,'av1')
    report.update(encoder='av1_amf',exactAdapterVerified=False,syntheticInput=True)
    save(out,'amf-4k60.json',report)

def fixture(out,media,w,h,d):
    import numpy as np, cv2 as cv
    from plate import PlateScene
    from engine import encode
    from quality import technical_report
    from resource_guard import available_ram
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):raise Blocked('ffmpeg/ffprobe missing')
    reasons=fixture_reasons(w,available_ram(),shutil.disk_usage(media).free)
    if reasons:raise Blocked('; '.join(reasons))
    # Reuse R132 exact photo if already downloaded; never treat arbitrary local files as approved assets.
    candidates=[Path.home()/'Downloads'/'sea.jpg',ENGINE/'qa-r133'/'sea.jpg']
    photo=next((p for p in candidates if p.is_file() and sha(p)=='19d5cb3d5cfadffcf2e3493db0d9356a693b45f9e2ff3788f9dfc529cd8e8dd4'),None)
    root=media/f'fixture-{w}-{d}';root.mkdir()
    if photo and w==1920:
        a=cv.imread(str(photo));source='R132 exact review plate; rights pending'
    else:
        rng=np.random.default_rng(42)
        small=rng.integers(10,240,(h//8,w//8,3),np.uint8)
        a=cv.resize(small,(w,h),interpolation=cv.INTER_CUBIC)
        source='synthetic diagnostic texture; not a photograph'
    if a is None or a.shape!=(h,w,3):raise RuntimeError('fixture dimensions')
    def asset(name,img):
        p=root/name
        if not cv.imwrite(str(p),img):raise RuntimeError('fixture write failed')
        return dict(path=name,sha256=sha(p),provenance=source,license='review-only diagnostic fixture')
    spec=dict(plate=asset('plate.png',a),renderer_backend='cpu',layers=[])
    # Separate diagnostic regions; third uses the existing reduced smoke solver.
    for j,(x0,x1,y0,y1) in enumerate(((.08,.32,.08,.28),(.60,.90,.63,.87),(.45,.55,.31,.52))):
        mask=np.zeros((h,w),np.uint8);mask[int(h*y0):int(h*y1),int(w*x0):int(w*x1)]=255
        mask=cv.GaussianBlur(mask,(0,0),max(2,w/480))
        m=asset(f'mask{j}.png',mask)
        if j==2:spec['layers'].append(dict(mode='fluid_smoke',mask=m,grid_width=64,grid_height=48,simulation_frames=48,seed=17,opacity=.55))
        else:spec['layers'].append(dict(mode='motion_fields',mask=m,flow_top=[.02,-.008],flow_bottom=[.008,.01],cycles=j+1))
    recipe=root/'recipe.json';recipe.write_text(json.dumps(spec),encoding='utf-8')
    scene=PlateScene(recipe,w,h,d)
    first=scene.frame(0);quarter=scene.frame(d/8)
    np.testing.assert_array_equal(first,scene.frame(d))
    if np.array_equal(first,quarter):raise RuntimeError('no diagnostic motion')
    p=media/f'plate-{w}x{h}-{d}s.webm'
    t=time.perf_counter()
    with scene.render_session():report=technical_report(p,w,h,60,d,encode(scene,p,w,h,60,d))
    from temporal_verify import analyze,motion_field_period
    # Screening is recorded as measured; the diagnostic render itself is not approval either way.
    report['temporal']=analyze(p,w,h,60,d)
    report['declaredMotionPeriod']=motion_field_period(spec,d)
    report.update(source=source,renderAndValidationSeconds=time.perf_counter()-t,aiInference=False,approved=False,installerEligible=False,mediaBytes=p.stat().st_size)
    save(out,f'plate-{w}-{d}.json',report)


def reviewed_bundle(kind):
    root=ENGINE.parents[1]
    places=[root/'QA-MODELS']
    downloads=Path.home()/'Downloads'
    if downloads.is_dir():
        places.extend(p/'QA-MODELS' for p in downloads.glob('OPSIS*') if p.is_dir())
    for p in places:
        manifest=p/(kind+'.json');pin=p/(kind+'.trusted.sha256');bundle=p/kind
        if not (manifest.is_file() and pin.is_file() and bundle.is_dir()):continue
        digest=pin.read_text(encoding='ascii').strip().lower()
        if sha(manifest)!=digest:raise RuntimeError('reviewed bundle manifest hash mismatch')
        doc=json.loads(manifest.read_text(encoding='utf-8'))
        if doc.get('licenseReviewed') is not True:raise Blocked('model license review required')
        return bundle,manifest,digest,doc
    raise Blocked('no reviewed local '+kind+' bundle; no unsafe executable download')

def ncnn(out,media,kind):
    import numpy as np
    from PIL import Image
    from ncnn_backend import enhance
    select_adapter()
    root,manifest,_,doc=reviewed_bundle(kind)
    gpu=doc.get('qaGpuId')
    if type(gpu) is not int or not 0<=gpu<=15 or '7900 gre' not in str(doc.get('qaGpuName','')).casefold():raise Blocked('reviewed NCNN adapter mapping absent')
    a=np.zeros((128,128,3),np.uint8);a[20:90,20:90]=[80,150,230]
    b=np.roll(a,8,axis=1)
    first=media/(kind+'-input-a.png');second=media/(kind+'-input-b.png')
    Image.fromarray(a).save(first);Image.fromarray(b).save(second)
    p=media/(kind+'-output.webp')
    result=enhance(kind,root,manifest,first,p,second=second if kind=='rife' else None,scale=4,gpu=gpu,timeout=600)
    result.update(exactPhysicalAdapterIndependentlyVerified=False)
    save(out,kind+'-actual-inference.json',result)

def diffusion(out,media):
    from sd_cpp_backend import generate
    select_adapter()
    root,manifest,pin,doc=reviewed_bundle('sd')
    backend=doc.get('qaBackend')
    if not isinstance(backend,str) or not backend.startswith('vulkan') or '7900 gre' not in str(doc.get('qaGpuName','')).casefold():raise Blocked('reviewed sd.cpp adapter mapping absent')
    result=generate(root,manifest,pin,media/'sd-still.webp','A photorealistic rocky seashore under drifting clouds',width=512,height=288,steps=12,backend=backend,timeout=1800)
    save(out,'sd-actual-inference.json',result)

if __name__=='__main__':
    out=Path(sys.argv[2]);media=Path(sys.argv[3])
    try:
        job=sys.argv[1]
        if job=='compute':vulkan_compute(out)
        elif job=='vulkan':vulkan_render(out)
        elif job=='vulkan4k':vulkan_render(out,True)
        elif job=='amf':amf(out,media)
        elif job in ('realesrgan','rife'):ncnn(out,media,job)
        elif job=='sd':diffusion(out,media)
        elif job.startswith('plate-'):
            _,w,d=job.split('-');w,d=int(w),int(d);fixture(out,media,w,w*9//16,d)
        else:raise ValueError('unknown worker')
    except Blocked as e:
        print('BLOCKED:',e,flush=True);sys.exit(2)
