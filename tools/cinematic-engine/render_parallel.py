"""Ordered independent render chunks. Each boundary is an integer second."""
from pathlib import Path
import argparse,subprocess,concurrent.futures,tempfile,json
from quality import technical_report
from safe_runner import require_new_paths,publish_outputs
from scenes import SCENES
import cv2 as cv
import numpy as np

def chunk(args):
 name,w,h,fps,d,start,end,path,detail_strength,denoise_strength=args
 cv.setNumThreads(1);s=SCENES[name](w,h,d)
 denoise=None
 if denoise_strength:
  from edge_denoise import EdgeDenoise
  denoise=EdgeDenoise(strength=denoise_strength)
 detail=None
 if detail_strength:
  from adaptive_detail import AdaptiveDetail
  detail=AdaptiveDetail(strength=detail_strength)
 p=subprocess.Popen(['ffmpeg','-hide_banner','-loglevel','error','-n','-f','rawvideo','-pix_fmt','bgr24','-s',f'{w}x{h}','-r',str(fps),'-i','-','-an','-c:v','libvpx-vp9','-pix_fmt','yuv420p','-b:v','0','-crf','25','-deadline','realtime','-cpu-used','8','-row-mt','1','-threads','1','-g',str(fps*5),str(path)],stdin=subprocess.PIPE)
 try:
  for i in range(start,end):
   frame=s.frame(i/fps)
   if denoise is not None:frame=denoise.process(frame)
   if detail is not None:frame=detail.process(frame)
   p.stdin.write(frame.tobytes())
   if (i-start)%150==0:print(f'chunk {start}: {i-start}/{end-start}',flush=True)
  p.stdin.close()
  if p.wait()!=0:raise RuntimeError('ffmpeg failed')
 except BaseException:
  p.kill();p.wait();raise
 return path

def run(name,path,w=1920,h=1080,fps=60,d=30,workers=3,*,detail_strength=0,denoise_strength=0):
 path=Path(path).resolve();path.parent.mkdir(parents=True,exist_ok=True)
 if path.suffix.lower()!='.webm' or min(w,h,fps,d,workers)<=0:raise ValueError('invalid parallel render specification')
 if not isinstance(detail_strength,(int,float)) or not np.isfinite(detail_strength) or not 0<=detail_strength<=1:raise ValueError('invalid detail strength')
 if not isinstance(denoise_strength,(int,float)) or not np.isfinite(denoise_strength) or not 0<=denoise_strength<=1:raise ValueError('invalid denoise strength')
 require_new_paths((path,path.with_suffix('.webp'),path.with_suffix('.json')))
 s=SCENES[name](w,h,d);a=s.frame(0)
 if a.shape!=(h,w,3) or a.dtype!=np.uint8 or not np.array_equal(a,s.frame(d)):raise ValueError('invalid/nonperiodic scene endpoint')
 del s
 if denoise_strength:
  from edge_denoise import EdgeDenoise
  a=EdgeDenoise(strength=denoise_strength,reuse=False).process(a)
 if detail_strength:
  from adaptive_detail import AdaptiveDetail
  a=AdaptiveDetail(strength=detail_strength,reuse=False).process(a)
 with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
  root=Path(tmp);still=root/'preview.webp';staged=root/'video.webm';meta=root/'report.json'
  if not cv.imwrite(str(still),a,[cv.IMWRITE_WEBP_QUALITY,94]):raise RuntimeError('preview write failed')
  del a
  workers=min(workers,d,4);bounds=[i*d//workers*fps for i in range(workers+1)];jobs=[(name,w,h,fps,d,bounds[i],bounds[i+1],root/f'{i}.webm',detail_strength,denoise_strength) for i in range(workers)]
  with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as pool:segments=list(pool.map(chunk,jobs))
  manifest=root/'concat.txt';manifest.write_text(''.join(f"file '{p.name}'\n" for p in segments));subprocess.run(['ffmpeg','-v','error','-n','-f','concat','-safe','0','-i',str(manifest),'-c','copy',str(staged)],check=True)
  report=technical_report(staged,w,h,fps,d)
  if detail_strength:report.update({'adaptiveDetailStrength':detail_strength,'manualVisualReviewRequired':True,'approved':False,'installerEligible':False})
  if denoise_strength:report.update({'edgeDenoiseStrength':denoise_strength,'manualVisualReviewRequired':True,'approved':False,'installerEligible':False})
  meta.write_text(json.dumps(report,indent=2))
  publish_outputs(((still,path.with_suffix('.webp')),(meta,path.with_suffix('.json')),(staged,path)))
  return report
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--scene',required=True,choices=list(SCENES));p.add_argument('--output',type=Path,required=True);p.add_argument('--workers',type=int,default=3);p.add_argument('--detail-strength',type=float,default=0);p.add_argument('--denoise-strength',type=float,default=0);a=p.parse_args();print(json.dumps(run(a.scene,a.output,workers=a.workers,detail_strength=a.detail_strength,denoise_strength=a.denoise_strength),indent=2),flush=True)
