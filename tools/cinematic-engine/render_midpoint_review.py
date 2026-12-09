"""Evaluate 60 inferred full-size midpoints against withheld decoded review frames."""
import argparse,json,tempfile,shutil,time
from pathlib import Path
import cv2 as cv
import numpy as np
import torch
from midpoint_v2 import load_model
from train_midpoint_review import digest,VIDEO_SHA
from safe_runner import bounded,require_new_paths,publish_outputs

START=720
COUNT=120


def render(video,weights,sha,output):
    video,output=Path(video),Path(output).absolute();side=output.with_suffix('.json')
    if not output.name.endswith('-AI-REVIEW.webm') or not output.parent.is_dir():raise ValueError('review output required')
    require_new_paths((output,side))
    if video.is_symlink() or not video.is_file() or video.stat().st_size>64*1024**2 or digest(video)!=VIDEO_SHA:raise ValueError('review source mismatch')
    if shutil.disk_usage(output.parent).free<256*1024**2:raise RuntimeError('insufficient disk space')
    cv.setNumThreads(1);torch.set_num_threads(2);net=load_model(weights,sha);frames=[];start=time.monotonic()
    cap=cv.VideoCapture(str(video));i=0
    try:
        if not cap.isOpened() or abs(cap.get(cv.CAP_PROP_FPS)-60)>.001:raise ValueError('review source fps')
        while i<=START+COUNT:
            ok,frame=cap.read()
            if not ok:break
            if frame.shape!=(360,640,3):raise ValueError('review source dimensions')
            if i>=START:frames.append(frame[:,:,::-1].copy())
            i+=1
    finally:cap.release()
    if len(frames)!=COUNT+1 or digest(video)!=VIDEO_SHA:raise ValueError('source changed or incomplete')
    def tensor(q):return torch.from_numpy(q).permute(2,0,1)[None].float()/255
    errors=[];provenance=[]
    with tempfile.TemporaryDirectory(prefix='.opsis-v2-review-',dir=output.parent) as tmp:
        root=Path(tmp);raw=root/'frames.rgb';out=root/'candidate.webm';meta=root/'candidate.json'
        with raw.open('xb') as f,torch.inference_mode():
            for i in range(0,COUNT,2):
                a,b,y=map(tensor,(frames[i],frames[i+2],frames[i+1]));q=net(a,b)
                if not torch.isfinite(q).all():raise RuntimeError('nonfinite midpoint')
                result=(q[0].permute(1,2,0).numpy()*255+.5).astype(np.uint8)
                base=((frames[i].astype(np.float64)+frames[i+2])/2+.5).astype(np.uint8)
                target=frames[i+1].astype(np.float64)
                errors.append([float(np.mean(((base-target)/255)**2)),float(np.mean(((result-target)/255)**2))])
                f.write(frames[i].tobytes());f.write(result.tobytes())
                provenance.extend([{'index':i,'kind':'decoded-source','sourceIndices':[START+i]},{'index':i+1,'kind':'AI-interpolated-midpoint','sourceIndices':[START+i,START+i+2]}])
        def run(name,cmd,timeout):
            r=bounded(cmd,root,root/(name+'.log'),timeout,cpu_only=True)
            if r.returncode:raise RuntimeError(name+' failed: '+r.stdout[-1000:])
            return r.stdout
        run('encode',['ffmpeg','-v','error','-nostdin','-n','-f','rawvideo','-pix_fmt','rgb24','-s','640x360','-r','60','-i',str(raw),'-an','-c:v','libvpx-vp9','-pix_fmt','yuv420p','-b:v','0','-crf','25','-deadline','realtime','-cpu-used','8','-threads','2',str(out)],120)
        probe=json.loads(run('probe',['ffprobe','-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=codec_name,width,height,r_frame_rate,nb_read_frames:format=duration','-of','json',str(out)],60));s=probe['streams'][0]
        if (s['codec_name'],s['width'],s['height'],s['r_frame_rate'],int(s['nb_read_frames']))!=('vp9',640,360,'60/1',COUNT) or abs(float(probe['format']['duration'])-2)>.02:raise ValueError('unexpected output profile')
        run('decode',['ffmpeg','-v','error','-xerror','-nostdin','-i',str(out),'-f','null','-'],60)
        base,model=np.mean(errors,axis=0);report={'schema':1,'sourceSHA256':VIDEO_SHA,'weightsSHA256':sha,'mediaSHA256':digest(out),'width':640,'height':360,'fps':60,'decodedFrames':COUNT,'sourceFrames':60,'interpolatedFrames':60,'baselineMSE':float(base),'modelMSE':float(model),'improvementPercent':float(100*(base-model)/base) if base else None,'improvedFrames':sum(m<b for b,m in errors),'perFrameMSE':errors,'frameProvenance':provenance,'scope':'2-second non-looped review clip; pre-encode RGB8 scores against decoded withheld frames','elapsedSeconds':time.monotonic()-start,'approved':False,'installerEligible':False,'productionEligible':False,'nativeFrame':False,'seamlessLoopCertified':False}
        meta.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');publish_outputs(((meta,side),(out,output)))
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('video','weights','sha','output'):p.add_argument('--'+key,required=True)
    a=p.parse_args();print(json.dumps(render(a.video,a.weights,a.sha,a.output),indent=2))
