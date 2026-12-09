"""Render a bounded native-frame Mechanical Time review loop; never approve media."""
import argparse,hashlib,json,shutil,subprocess,tempfile,time
from pathlib import Path
import cv2 as cv
import numpy as np
from mechanical import MechanicalR2
from mechanical_fast import MechanicalFast
from resource_guard import available_ram
from safe_runner import require_new_paths,publish_outputs

PROFILES=((640,360),(960,540),(1920,1080))
FPS=60
DURATION=30
COUNT=FPS*DURATION

def digest(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def render(output,width=640,height=360,timeout=600):
    if (width,height) not in PROFILES or type(timeout) is not int or not 1<=timeout<=1800:
        raise ValueError('unsupported review profile')
    output=Path(output).absolute();still=output.with_suffix('.webp');side=output.with_suffix('.json')
    if not output.name.endswith('-REVIEW.webm') or not output.parent.is_dir():raise ValueError('review suffix and existing directory required')
    require_new_paths((output,still,side))
    raw_bytes=COUNT*width*height*3
    if shutil.disk_usage(output.parent).free<raw_bytes+512*1024**2:raise RuntimeError('insufficient staging disk')
    ram=available_ram()
    if ram is None or ram<512*1024**2+width*height*384:raise RuntimeError('insufficient available RAM')
    cv.setNumThreads(1);start=time.monotonic();end=start+timeout
    def remaining():
        left=end-time.monotonic()
        if left<=0:raise TimeoutError('review render deadline exceeded')
        return left
    fast=MechanicalFast(width,height,DURATION);base=MechanicalR2(width,height,DURATION)
    parity_times=(0,1/60,7.25,15.123,29+59/60,30)
    for t in parity_times:
        remaining();np.testing.assert_array_equal(fast.frame(t),base.frame(t))
    del base
    first=fast.frame(0);np.testing.assert_array_equal(first,fast.frame(DURATION))
    points={0,1,COUNT-2,COUNT-1};samples={};raw_digest=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix='.opsis-mechanical-review-',dir=output.parent) as tmp:
        p=Path(tmp);raw=p/'frames.bgr';video=p/'candidate.webm';preview=p/'preview.webp';meta=p/'report.json'
        with raw.open('xb') as f:
            for i in range(COUNT):
                remaining();frame=fast.frame(i/FPS)
                if frame.shape!=(height,width,3) or frame.dtype!=np.uint8:raise ValueError('invalid native frame')
                if i in points:samples[i]=frame.copy()
                data=frame.tobytes();f.write(data);raw_digest.update(data)
                if (i+1)%300==0:print(f'Native frames: {i+1}/{COUNT}',flush=True)
        if raw.stat().st_size!=raw_bytes:raise RuntimeError('raw frame count mismatch')
        if not cv.imwrite(str(preview),first,[cv.IMWRITE_WEBP_QUALITY,101]):raise RuntimeError('preview write failed')
        np.testing.assert_array_equal(cv.imread(str(preview)),first)
        subprocess.run(['ffmpeg','-v','error','-xerror','-nostdin','-n','-f','rawvideo','-pix_fmt','bgr24','-s',f'{width}x{height}','-r',str(FPS),'-i',str(raw),'-an','-c:v','libvpx-vp9','-pix_fmt','yuv420p','-b:v','0','-crf','25','-deadline','realtime','-cpu-used','8','-row-mt','1','-threads','2','-frames:v',str(COUNT),str(video)],check=True,timeout=remaining())
        j=json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=codec_name,width,height,r_frame_rate,nb_read_frames:format=duration','-of','json',str(video)],timeout=remaining()))
        s=j['streams'][0]
        if (s['codec_name'],s['width'],s['height'],s['r_frame_rate'],int(s['nb_read_frames']))!=('vp9',width,height,'60/1',COUNT) or abs(float(j['format']['duration'])-DURATION)>.02:raise ValueError('stream mismatch')
        pts=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_frames','-show_entries','frame=best_effort_timestamp_time','-of','json',str(video)],timeout=remaining()))
        times=np.asarray([float(x['best_effort_timestamp_time']) for x in pts['frames']]);err=float(np.max(np.abs(times-np.arange(COUNT)/FPS))) if len(times)==COUNT else float('inf')
        if not np.isfinite(times).all() or err>.0011 or np.any(np.diff(times)<=0):raise ValueError('cadence mismatch')
        subprocess.run(['ffmpeg','-v','error','-xerror','-nostdin','-threads','2','-i',str(video),'-f','null','-'],check=True,timeout=remaining())
        def mae(a,b):return float(np.mean(np.abs(a.astype(np.float32)-b.astype(np.float32))))
        before=mae(samples[0],samples[1]);after=mae(samples[COUNT-2],samples[COUNT-1]);seam=mae(samples[COUNT-1],samples[0])
        report={'schema':1,'sceneId':'cinematic-14','scope':'native review render; sampled pixel parity only','width':width,'height':height,'fps':FPS,'durationSeconds':DURATION,'nativeRenderedFrames':COUNT,'decodedFrames':int(s['nb_read_frames']),'codec':s['codec_name'],'rawFramesSHA256':raw_digest.hexdigest(),'mediaSHA256':digest(video),'previewSHA256':digest(preview),'mediaBytes':video.stat().st_size,'paritySamples':len(parity_times),'sourceEndpointExact':True,'maxTimestampErrorSeconds':err,'sourceSeamMAE':seam,'sourceStartAdjacentMAE':before,'sourceEndAdjacentMAE':after,'sourceSeamRatio':seam/max((before+after)/2,.01),'elapsedSeconds':time.monotonic()-start,'approved':False,'installerEligible':False,'productionEligible':False,'manualVisualReviewRequired':True}
        meta.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        publish_outputs(((preview,still),(meta,side),(video,output)))
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',required=True,type=Path);p.add_argument('--width',type=int,default=640);p.add_argument('--height',type=int,default=360);p.add_argument('--timeout',type=int,default=600);a=p.parse_args();print(json.dumps(render(a.output,a.width,a.height,a.timeout),indent=2))
