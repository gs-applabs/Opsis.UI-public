from pathlib import Path
import argparse,hashlib,json,subprocess,time
import cv2 as cv
import numpy as np
from motion_fields import MotionField
from skimage import data

cv.setNumThreads(1)
parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);parser.add_argument('--lossless',action='store_true');args=parser.parse_args()
out=args.output;out.mkdir(parents=True,exist_ok=True)
for filename in ('preview.webp','sample_075.webp','OPSIS-R131-photo-motion-30s.webm','report.json'):
    target=out/filename
    if target.exists() or target.is_symlink():raise FileExistsError(target)
source=Path(data.__file__).parent/'rocket.jpg'
raw=cv.imread(str(source));assert raw.shape==(427,640,3)
base=cv.resize(raw[67:427],(1920,1080),interpolation=cv.INTER_CUBIC)
# Hand-authored disjoint sky/low-cloud polygons; exclude launch hardware and lamps.
polygons=[[(58,300),(126,300),(127,315),(118,329),(61,323)],[(218,305),(279,309),(278,339),(226,332)],[(479,302),(553,306),(555,339),(486,326)]]
fields=[]
for points in polygons:
    p=np.asarray(points,np.int32)*3
    x,y,w,h=cv.boundingRect(p); pad=16;x=max(0,x-pad);y=max(0,y-pad);w=min(1920-x,w+2*pad);h=min(1080-y,h+2*pad)
    mask=np.zeros((h,w),np.uint8);cv.fillPoly(mask,[p-[x,y]],255)
    mask=cv.GaussianBlur(mask,(0,0),5).astype(np.float32)/255
    mask[:1]=mask[-1:]=0;mask[:,:1]=mask[:,-1:]=0
    flow=np.zeros((h,w,2),np.float32);flow[...,0]=100;flow[...,1]=-8
    fields.append((x,y,w,h,MotionField(base[y:y+h,x:x+w],mask,flow,1800)))
def frame(i):
    a=base.copy()
    for x,y,w,h,m in fields:a[y:y+h,x:x+w]=m.frame(i)
    return a
assert np.array_equal(frame(0),frame(1800))
assert not np.array_equal(frame(0),frame(450))
if not cv.imwrite(str(out/'preview.webp'),frame(0),[cv.IMWRITE_WEBP_QUALITY,95]):raise RuntimeError('preview write failed')
if not cv.imwrite(str(out/'sample_075.webp'),frame(450),[cv.IMWRITE_WEBP_QUALITY,95]):raise RuntimeError('sample write failed')
p=out/'OPSIS-R131-photo-motion-30s.webm';assert not p.exists()
cmd=['ffmpeg','-hide_banner','-loglevel','error','-n','-f','rawvideo','-pix_fmt','bgr24','-s','1920x1080','-r','60','-i','-','-an','-c:v','libvpx-vp9','-pix_fmt','yuv420p','-b:v','0','-crf','30','-deadline','realtime','-cpu-used','8','-row-mt','1','-threads','4','-g','300',str(p)]
if args.lossless:
    cmd[cmd.index('-crf')+1]='0'
    cmd[-1:-1]=['-lossless','1']
t=time.perf_counter();proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
try:
    for i in range(1800):
        proc.stdin.write(frame(i).tobytes())
        if i%300==0:print('rendered',i,flush=True)
    proc.stdin.close();assert proc.wait()==0
except BaseException:
    proc.kill();proc.wait();p.unlink(missing_ok=True);raise
elapsed=time.perf_counter()-t
probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=codec_name,width,height,r_frame_rate,nb_read_frames:format=duration','-of','json',str(p)]));print(probe,flush=True)
s=probe['streams'][0];assert (s['codec_name'],s['width'],s['height'],s['r_frame_rate'],int(s['nb_read_frames']))==('vp9',1920,1080,'60/1',1800)
assert abs(float(probe['format']['duration'])-30)<.02
subprocess.run(['ffmpeg','-v','error','-xerror','-threads','2','-i',str(p),'-f','null','-'],check=True)
pts=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_frames','-show_entries','frame=best_effort_timestamp_time','-of','json',str(p)]))
a=np.array([float(x['best_effort_timestamp_time']) for x in pts['frames']]);assert len(a)==1800 and np.all(np.diff(a)>0);err=float(np.max(np.abs(a-np.arange(1800)/60)));assert err<=.0011
cap=cv.VideoCapture(str(p));sel={};n=0
while True:
    ok,f=cap.read()
    if not ok:break
    if n in (0,1,450,1798,1799):sel[n]=f
    n+=1
cap.release();assert n==1800
mae=lambda a,b:float(np.mean(np.abs(a.astype(np.float32)-b.astype(np.float32))))
report={'source':'scikit-image 0.26.0 rocket.jpg, SpaceX public-domain photo','sourceSHA256':hashlib.sha256(source.read_bytes()).hexdigest(),'sourceDimensions':[640,427],'outputDimensions':[1920,1080],'fps':60,'seconds':30,'frames':n,'codec':'VP9','losslessYUV420P':args.lossless,'renderSeconds':elapsed,'cadenceMaxErrorSeconds':err,'rawLoopEndpointExact':True,'decodedSeamMAE':mae(sel[1799],sel[0]),'decodedStartAdjacentMAE':mae(sel[0],sel[1]),'decodedEndAdjacentMAE':mae(sel[1798],sel[1799]),'decodedQuarterMotionMAE':mae(sel[0],sel[450]),'videoSHA256':hashlib.sha256(p.read_bytes()).hexdigest(),'bytes':p.stat().st_size,'gpu':False,'aiInference':False,'nativeSourceFHD':False,'approved':False,'installerEligible':False,'manualVisualReviewRequired':True}
(out/'report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2),flush=True)
