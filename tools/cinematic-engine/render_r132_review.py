from pathlib import Path
import cv2 as cv, numpy as np, subprocess, json, hashlib, time
from motion_layer import MotionLayer
p=Path(__file__).parent
cv.setNumThreads(1)
base=cv.imread(str(p/'sea.jpg')); assert base.shape==(1080,1920,3)
regions=[('clouds',[(80,30),(800,30),(930,125),(870,235),(440,305),(80,240)],[.045,.004],[.025,-.002],1),('water',[(1300,664),(1840,624),(1880,770),(1840,1000),(1300,1000),(1170,870)],[.008,.012],[.025,.018],3)]
layers=[]; masks=[]
for name,pts,top,bottom,cycles in regions:
 m=np.zeros(base.shape[:2],np.uint8);cv.fillPoly(m,[np.array(pts,np.int32)],255);m=cv.GaussianBlur(m,(0,0),18);cv.imwrite(str(p/(name+'.png')),m)
 m=m.astype(np.float32)/255; masks.append(m);layers.append(MotionLayer(base,m,flow_top=top,flow_bottom=bottom,cycles=cycles))
active=np.logical_or.reduce([m>0 for m in masks])
def frame(i):
 a=base.copy()
 for l in layers:l.apply(a,i/60,30)
 return a
start=frame(0);assert np.array_equal(start,frame(1800));assert np.array_equal(start[~active],base[~active]);assert not np.array_equal(start,frame(450))
cv.imwrite(str(p/'first.webp'),start,[cv.IMWRITE_WEBP_QUALITY,95]);cv.imwrite(str(p/'quarter.webp'),frame(450),[cv.IMWRITE_WEBP_QUALITY,95])
video=p/'OPSIS-R132-Sea-and-Clouds.webm'; assert not video.exists()
cmd=['ffmpeg','-hide_banner','-loglevel','error','-n','-f','rawvideo','-pix_fmt','bgr24','-s','1920x1080','-r','60','-i','-','-an','-c:v','libvpx-vp9','-pix_fmt','yuv420p','-b:v','0','-crf','0','-lossless','1','-deadline','realtime','-cpu-used','8','-row-mt','1','-threads','3','-g','300',str(video)]
t=time.perf_counter();proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
try:
 for i in range(1800):
  proc.stdin.write(frame(i).tobytes())
  if i%300==0:print('rendered',i,flush=True)
 proc.stdin.close()
 if proc.wait()!=0:raise RuntimeError('encode failed')
except BaseException:
 proc.kill();proc.wait();video.unlink(missing_ok=True);raise
elapsed=time.perf_counter()-t
probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=codec_name,width,height,r_frame_rate,nb_read_frames:format=duration','-of','json',str(video)]));s=probe['streams'][0];assert (s['codec_name'],s['width'],s['height'],s['r_frame_rate'],int(s['nb_read_frames']))==('vp9',1920,1080,'60/1',1800);assert abs(float(probe['format']['duration'])-30)<.02
subprocess.run(['ffmpeg','-v','error','-xerror','-threads','2','-i',str(video),'-f','null','-'],check=True)
cap=cv.VideoCapture(str(video));sel={};n=0
while True:
 ok,f=cap.read()
 if not ok:break
 if n in (0,1,450,1798,1799):sel[n]=f
 n+=1
cap.release();assert n==1800
mae=lambda a,b:float(np.mean(np.abs(a.astype(np.float32)-b.astype(np.float32))))
report={'source':'TeX Live beamertheme-npbt NPBT_SC_background.jpg, candidate historical CC0 record filename mismatch; review only','sourceSHA256':hashlib.sha256((p/'sea.jpg').read_bytes()).hexdigest(),'sourceDimensions':[1920,1080],'outputDimensions':[1920,1080],'fps':60,'seconds':30,'frames':n,'codec':'VP9','losslessYUV420P':True,'renderSeconds':elapsed,'rawLoopEndpointExact':True,'rawAnchorsExact':True,'animatedMaskFraction':float(active.mean()),'decodedSeamMAE':mae(sel[1799],sel[0]),'decodedStartAdjacentMAE':mae(sel[0],sel[1]),'decodedEndAdjacentMAE':mae(sel[1798],sel[1799]),'decodedQuarterMotionMAE':mae(sel[0],sel[450]),'videoSHA256':hashlib.sha256(video.read_bytes()).hexdigest(),'bytes':video.stat().st_size,'gpu':False,'aiInference':False,'approved':False,'installerEligible':False,'manualVisualReviewRequired':True}
(p/'report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2),flush=True)
