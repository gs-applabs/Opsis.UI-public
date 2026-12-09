"""Bounded full-loop review encoder. Never approves or packages wallpaper media."""
import argparse, hashlib, json, shutil, subprocess, tempfile, time
from pathlib import Path
import cv2 as cv
import numpy as np
from aurora_meridian import AuroraMeridian, PROFILES, FPS, SECONDS, FRAMES
from resource_guard import available_ram
from safe_runner import require_new_paths, publish_outputs


def digest(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def seam(samples):
    def mae(a,b):return float(np.mean(np.abs(a.astype(np.float32)-b.astype(np.float32))))
    start,end=mae(samples[0],samples[1]),mae(samples[-2],samples[-1]);join=mae(samples[-1],samples[0])
    return {'startAdjacentMAE':start,'endAdjacentMAE':end,'seamMAE':join,'seamRatio':join/max((start+end)/2,.01)}


def render(output,width=1920,height=1080,timeout=600,lossless=False):
    if (width,height) not in PROFILES or type(lossless) is not bool or type(timeout) is not int or not 1<=timeout<=1800:raise ValueError('invalid review profile')
    output=Path(output).absolute();preview=output.with_suffix('.webp');side=output.with_suffix('.json')
    if not output.name.endswith('-REVIEW.webm') or not output.parent.is_dir():raise ValueError('review suffix and existing directory required')
    require_new_paths((output,preview,side))
    ram=available_ram();minimum=384*1024**2+width*height*100
    if ram is None or ram<minimum:raise RuntimeError('insufficient available RAM')
    if shutil.disk_usage(output.parent).free<1024**3:raise RuntimeError('insufficient free disk')
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):raise RuntimeError('FFmpeg/FFprobe required')
    cv.setNumThreads(2);start=time.monotonic();end=start+timeout
    def remaining():
        left=end-time.monotonic()
        if left<=0:raise TimeoutError('review deadline exceeded')
        return left
    scene=AuroraMeridian(width,height);first=scene.frame(0)
    np.testing.assert_array_equal(first,scene.frame(FRAMES))
    with tempfile.TemporaryDirectory(prefix='.opsis-aurora-',dir=output.parent) as tmp:
        root=Path(tmp);video=root/'draft.webm';still=root/'draft.webp';report_path=root/'draft.json'
        if not cv.imwrite(str(still),first,[cv.IMWRITE_WEBP_QUALITY,101]):raise RuntimeError('preview export failed')
        np.testing.assert_array_equal(cv.imread(str(still)),first)
        raw=root/'frames.bgr';raw_bytes=FRAMES*width*height*3
        if shutil.disk_usage(root).free<raw_bytes+1024**3:raise RuntimeError('insufficient raw staging disk')
        raw_sha=hashlib.sha256();samples=[]
        with raw.open('xb') as f:
            for i in range(FRAMES):
                remaining();frame=scene.frame(i)
                if frame.shape!=(height,width,3) or frame.dtype!=np.uint8:raise ValueError('invalid frame')
                if i in (0,1,FRAMES-2,FRAMES-1):samples.append(cv.resize(frame,(480,270),interpolation=cv.INTER_AREA))
                b=frame.tobytes();f.write(b);raw_sha.update(b)
                if (i+1)%300==0:print(f'Native frames {i+1}/{FRAMES}',flush=True)
        if raw.stat().st_size!=raw_bytes:raise RuntimeError('raw frame count mismatch')
        def run(args):return subprocess.check_output(args,stderr=subprocess.STDOUT,timeout=remaining())
        encoder=['-lossless','1'] if lossless else ['-crf','25']
        run(['ffmpeg','-v','error','-xerror','-nostdin','-n','-f','rawvideo','-pix_fmt','bgr24','-s',f'{width}x{height}','-r',str(FPS),'-i',str(raw),'-an','-c:v','libvpx-vp9','-pix_fmt','yuv420p','-b:v','0',*encoder,'-deadline','realtime','-cpu-used','8','-row-mt','1','-threads','4','-frames:v',str(FRAMES),str(video)])
        raw.unlink()
        doc=json.loads(run(['ffprobe','-v','error','-count_frames','-show_streams','-show_format','-of','json',str(video)]))
        streams=doc['streams']
        if len(streams)!=1:raise ValueError('expected one video stream')
        s=streams[0]
        if (s['codec_name'],s['width'],s['height'],s['r_frame_rate'],s['pix_fmt'],int(s['nb_read_frames']))!=('vp9',width,height,'60/1','yuv420p',FRAMES) or abs(float(doc['format']['duration'])-SECONDS)>.02:raise ValueError('unexpected stream profile')
        pts=json.loads(run(['ffprobe','-v','error','-select_streams','v:0','-show_frames','-show_entries','frame=best_effort_timestamp_time','-of','json',str(video)]))
        times=np.asarray([float(x['best_effort_timestamp_time']) for x in pts['frames']])
        if len(times)!=FRAMES or not np.isfinite(times).all() or np.any(np.diff(times)<=0):raise ValueError('invalid timestamps')
        err=float(np.max(np.abs(times-np.arange(FRAMES)/FPS)))
        if err>.0011:raise ValueError('cadence mismatch')
        run(['ffmpeg','-v','error','-xerror','-nostdin','-threads','2','-i',str(video),'-f','null','-'])
        cap=cv.VideoCapture(str(video));decoded=[];count=0
        try:
            if not cap.isOpened():raise RuntimeError('OpenCV decode unavailable')
            while count<=FRAMES:
                remaining();ok,frame=cap.read()
                if not ok:break
                if frame.shape!=(height,width,3):raise ValueError('decoded frame size mismatch')
                if count in (0,1,FRAMES-2,FRAMES-1):decoded.append(cv.resize(frame,(480,270),interpolation=cv.INTER_AREA))
                count+=1
        finally:cap.release()
        if count!=FRAMES or len(decoded)!=4:raise ValueError('independent decode count mismatch')
        report={'schema':1,'scene':'Aurora Meridian','scope':'original stylized procedural landscape; review only','width':width,'height':height,'fps':FPS,'durationSeconds':SECONDS,'nativeFrames':FRAMES,'decodedFrames':count,'codec':'vp9','pixelFormat':'yuv420p','vp9Lossless':lossless,'sourceEndpointExact':True,'rawFramesSHA256':raw_sha.hexdigest(),'mediaSHA256':digest(video),'previewSHA256':digest(still),'mediaBytes':video.stat().st_size,'maxTimestampErrorSeconds':err,'sourceSeam480x270':seam(samples),'decodedSeam480x270':seam(decoded),'elapsedSeconds':time.monotonic()-start,'externalAssets':False,'aiFrames':0,'physicalGPUCertified':False,'approved':False,'installerEligible':False,'productionEligible':False,'manualVisualReviewRequired':True}
        report_path.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');publish_outputs(((still,preview),(report_path,side),(video,output)))
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',required=True,type=Path);p.add_argument('--width',type=int,default=1920);p.add_argument('--height',type=int,default=1080);p.add_argument('--timeout',type=int,default=600);p.add_argument('--lossless',action='store_true');a=p.parse_args();print(json.dumps(render(a.output,a.width,a.height,a.timeout,a.lossless),indent=2))
