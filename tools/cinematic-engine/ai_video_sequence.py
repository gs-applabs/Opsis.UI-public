"""Experimental Mechanical Time neural midpoint sequence, CPU only."""
import hashlib,json,shutil,subprocess,tempfile,time
from pathlib import Path
import numpy as np
import torch
from midpoint_v2 import load_model
from midpoint_tiles import tiled
from playback_variant import probe,validate,digest,MAX_BYTES
from resource_guard import available_ram
from safe_runner import require_new_paths,publish_outputs

PROFILES=((256,144),(960,540),(1920,1080),(3840,2160))

def settings(width,height,seconds,timeout):
    if any(type(x) is not int for x in (width,height,seconds,timeout)) or (width,height) not in PROFILES or not 1<=seconds<=30 or not 1<=timeout<=7200:
        raise ValueError('invalid bounded video settings')
    return seconds*30

def render_candidate(weights,sha256,output,width=256,height=144,seconds=30,timeout=600,*,ffmpeg='ffmpeg',ffprobe='ffprobe'):
    count=settings(width,height,seconds,timeout)
    output=Path(output).absolute();side=output.with_suffix('.json')
    if not output.name.endswith('-AI-VIDEO-CANDIDATE.webm') or not output.parent.is_dir():raise ValueError('candidate suffix and existing directory required')
    require_new_paths((output,side))
    raw_bytes=count*2*width*height*3
    if raw_bytes>32*1024**3 or shutil.disk_usage(output.parent).free<raw_bytes+2*1024**3:raise RuntimeError('insufficient staging disk budget')
    ram=available_ram()
    if ram is None or ram<1024**3+width*height*256:raise RuntimeError('insufficient available RAM')
    end=time.monotonic()+timeout
    def remaining():
        left=end-time.monotonic()
        if left<=0:raise TimeoutError('video candidate deadline exceeded')
        return left
    torch.set_num_threads(2)
    import cv2
    from mechanical import MechanicalR2
    cv2.setNumThreads(1)
    net=load_model(weights,sha256)
    scene=MechanicalR2(width,height,30)
    def source(t):
        remaining()
        bgr=scene.frame(t)
        if bgr.shape!=(height,width,3) or bgr.dtype!=np.uint8:raise ValueError('invalid scene frame')
        return np.ascontiguousarray(bgr[:,:,::-1])
    def tensor(rgb):return torch.from_numpy(rgb.copy()).permute(2,0,1).unsqueeze(0).float()/255
    first=source(0);a=first;entries=[];baseline_sum=0.;model_sum=0.;improved=0
    with tempfile.TemporaryDirectory(prefix='.opsis-ai-video-',dir=output.parent) as temp:
        stage=Path(temp);raw=stage/'frames.rgb';video=stage/'candidate.webm';meta=stage/'candidate.json'
        with raw.open('xb') as f:
            def append(rgb,kind,indices):
                data=rgb.tobytes();f.write(data);idx=len(entries)
                entries.append({'index':idx,'ptsSeconds':idx/60,'provenance':kind,'sourceIndices':indices,'preEncodeSHA256':hashlib.sha256(data).hexdigest()})
            for i in range(count):
                remaining();b=source((i+1)/30)
                if seconds==30 and i==count-1 and not np.array_equal(b,first):raise RuntimeError('scene endpoint mismatch')
                append(a,'native-render',[i])
                ta,tb=tensor(a),tensor(b);q=tiled(net,ta,tb)
                ref=tensor(source((2*i+1)/60))
                base=float(((ta+tb)*.5-ref).square().mean());err=float((q-ref).square().mean())
                baseline_sum+=base;model_sum+=err;improved+=err<base
                rgb=(q[0].permute(1,2,0).numpy()*255+.5).astype(np.uint8)
                append(rgb,'AI-interpolated-midpoint',[i,i+1]);a=b
                if (i+1)%150==0:print(f'Generated {2*(i+1)}/{count*2} frames',flush=True)
        if raw.stat().st_size!=raw_bytes:raise RuntimeError('raw frame count mismatch')
        endpoint=hashlib.sha256(a.tobytes()).hexdigest()
        command=[str(ffmpeg),'-hide_banner','-v','error','-xerror','-nostdin','-n','-f','rawvideo','-pixel_format','rgb24','-video_size',f'{width}x{height}','-framerate','60','-i',str(raw),'-an','-c:v','libvpx-vp9','-pix_fmt','yuv420p','-b:v','0','-crf','25','-deadline','realtime','-cpu-used','8','-row-mt','1','-threads','2','-frames:v',str(count*2),'-fs',str(MAX_BYTES),'-f','webm',str(video)]
        subprocess.run(command,stdin=subprocess.DEVNULL,check=True,timeout=remaining())
        if not 0<video.stat().st_size<MAX_BYTES:raise RuntimeError('candidate media budget exceeded')
        report=validate(probe(video,ffprobe,timeout=remaining()),(width,height,60),seconds)
        remaining()
        report.update(schema=1,sceneId='14-mechanical-time-r2',scope='experimental image-conditioned midpoint video; not text-to-video',weightsSHA256=sha256,nativeRenderedFrames=count,aiInterpolatedFrames=count,sourceFps=30,outputFps=60,frameProvenance=entries,endpointSourceSHA256=endpoint,endpointMatchesFirst=endpoint==entries[0]['preEncodeSHA256'],mediaSHA256=digest(video),mediaBytes=video.stat().st_size,approved=False,installerEligible=False,productionEligible=False,seamlessLoopCertified=False,manualVisualReviewRequired=True,device='cpu',quality={'referenceFrames':count,'baselineMSE':baseline_sum/count,'modelMSE':model_sum/count,'improvedFrames':improved,'scope':'pre-encode same scene, includes training interval'})
        meta.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');publish_outputs(((video,output),(meta,side)))
    return report

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--weights',type=Path,required=True);p.add_argument('--sha256',required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--width',type=int,default=256);p.add_argument('--height',type=int,default=144);p.add_argument('--seconds',type=int,default=30);p.add_argument('--timeout',type=int,default=600)
    a=p.parse_args();d=render_candidate(a.weights,a.sha256,a.output,a.width,a.height,a.seconds,a.timeout)
    print(json.dumps({k:v for k,v in d.items() if k!='frameProvenance'},indent=2))
