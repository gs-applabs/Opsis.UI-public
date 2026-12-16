"""Offline deterministic scene renderer. Python, OpenCV, NumPy; optional trimesh."""
from pathlib import Path
import math, json, hashlib, subprocess, shutil, tempfile, os, threading
from safe_runner import require_new_paths, publish_outputs, stop_child
import numpy as np
import cv2 as cv
cv.setNumThreads(1)
TAU=math.tau

def noise(w,h,seed=1,scales=(8,24,80,240),weights=(.5,.25,.16,.09)):
    rng=np.random.default_rng(seed); out=np.zeros((h,w),np.float32)
    for n,a in zip(scales,weights):
        grid=rng.random((max(2,round(n*h/w)),n),dtype=np.float32)
        out+=a*cv.resize(grid,(w,h),interpolation=cv.INTER_CUBIC)
    return out

def ease(x):
    x=np.clip(x,0,1); return x*x*(3-2*x)

def phase(t,duration): return TAU*(t%duration)/duration

def alpha_over(dst,src,alpha):
    a=np.asarray(alpha,dtype=np.float32)
    if a.ndim==2:a=a[...,None]
    return np.clip(dst*(1-a)+src*a,0,255).astype(np.uint8)

def sprite(dst,rgba,center,scale=1,angle=0,opacity=1,emissive=False):
    """Premultiply before resampling: prevents dark transparent-edge halos."""
    h,w=rgba.shape[:2]; cx,cy=center; size=int(np.ceil(np.hypot(w,h)*scale))+4
    x=max(0,int(cx-size/2));y=max(0,int(cy-size/2));x2=min(dst.shape[1],int(cx+size/2)+1);y2=min(dst.shape[0],int(cy+size/2)+1)
    if x>=x2 or y>=y2:return
    a=rgba[:,:,3].astype(np.float32)/255
    p=np.dstack([rgba[:,:,:3]*a[...,None],a*255]).astype(np.float32)
    M=cv.getRotationMatrix2D((w/2,h/2),angle,scale);M[:,2]+=[cx-w/2-x,cy-h/2-y]
    q=cv.warpAffine(p,M,(x2-x,y2-y),flags=cv.INTER_LINEAR)
    roi=dst[y:y2,x:x2]; v=roi.astype(np.float32)
    if not emissive:v*=1-q[:,:,3:4]*(opacity/255)
    v+=q[:,:,:3]*opacity;roi[:]=np.uint8(np.clip(v,0,255))

def perspective(position,focal,center):
    x,y,z=position
    if z<=0:raise ValueError('object behind camera')
    return (center[0]+focal*x/z,center[1]+focal*y/z),focal/z

def masked_flow(img,mask,xmap,ymap):
    """Displace only pixels within a feathered mask; keep the rest untouched."""
    return alpha_over(img,cv.remap(img,xmap,ymap,cv.INTER_LINEAR,borderMode=cv.BORDER_REFLECT101),mask)

def load_mesh(path):
    """Actual local GLB/GLTF/OBJ/PLY/STL import; static geometry only, not rig evaluation."""
    import trimesh
    scene=trimesh.load(path,force='scene')
    mesh=scene.to_geometry() if hasattr(scene, "to_geometry") else scene.dump(concatenate=True)
    if not len(mesh.faces):raise ValueError('mesh has no triangles')
    return np.asarray(mesh.vertices),np.asarray(mesh.faces)

def render_mesh(vertices,faces,w=640,h=360,focal=400,color=(115,160,200)):
    """CPU triangle rasterizer, perspective-correct depth, simple diffuse shading."""
    v=np.asarray(vertices,float);faces=np.asarray(faces,int)
    out=np.zeros((h,w,4),np.uint8);depth=np.full((h,w),np.inf,np.float32)
    for ids in faces:
        p=v[ids];z=p[:,2]
        if np.any(z<=.01):continue
        xy=p[:,:2]/z[:,None]*focal+[w/2,h/2]
        a,b,c=xy; x0=max(0,int(np.floor(xy[:,0].min())));x1=min(w,int(np.ceil(xy[:,0].max()))+1);y0=max(0,int(np.floor(xy[:,1].min())));y1=min(h,int(np.ceil(xy[:,1].max()))+1)
        if x1<=x0 or y1<=y0:continue
        yy,xx=np.mgrid[y0:y1,x0:x1];den=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
        if abs(den)<1e-10:continue
        l=((b[1]-c[1])*(xx-c[0])+(c[0]-b[0])*(yy-c[1]))/den;m=((c[1]-a[1])*(xx-c[0])+(a[0]-c[0])*(yy-c[1]))/den;n=1-l-m
        d=1/np.maximum(l/z[0]+m/z[1]+n/z[2],1e-10);dr=depth[y0:y1,x0:x1];mask=(l>=0)&(m>=0)&(n>=0)&(d<dr)
        normal=np.cross(p[1]-p[0],p[2]-p[0]);normal/=max(np.linalg.norm(normal),1e-10);light=.28+.72*abs(normal@np.array([-.35,-.65,-.674]));rgba=np.array([*np.clip(np.array(color)*light,0,255),255],np.uint8)
        out[y0:y1,x0:x1][mask]=rgba;dr[mask]=d[mask]
    return out,depth

def media_probe(cmd,timeout=300,max_bytes=16*1024*1024):
    """Bound probe time and JSON memory; spool subprocess output to disk."""
    with tempfile.TemporaryFile() as output:
        subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=output,check=True,timeout=timeout)
        if output.tell()>max_bytes:raise ValueError('media probe output exceeds limit')
        output.seek(0)
        return json.load(output)

def validate(path,w,h,fps,duration):
    cmd=['ffprobe','-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=codec_name,width,height,r_frame_rate,nb_read_frames:format=duration','-of','json',str(path)]
    j=media_probe(cmd);s=j['streams'][0]
    if (s['codec_name'],s['width'],s['height'],s['r_frame_rate'],int(s['nb_read_frames']))!=('vp9',w,h,f'{fps}/1',fps*duration):raise ValueError(f'Unexpected stream: {j}')
    if not abs(float(j['format']['duration'])-duration)<.02:raise ValueError(f'Unexpected duration: {j}')
    subprocess.run(['ffmpeg','-v','error','-xerror','-threads','2','-i',str(path),'-f','null','-'],stdin=subprocess.DEVNULL,check=True,timeout=600)
    with open(path,'rb') as f:j['sha256']=hashlib.file_digest(f,'sha256').hexdigest()
    return j

def encode(scene,path,w=1920,h=1080,fps=60,duration=30,*,timeout=7200):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    preview=path.with_suffix('.webp')
    if path.suffix.lower()!='.webm' or min(w,h,fps,duration)<=0 or not math.isfinite(timeout) or not 1<=timeout<=14400:raise ValueError('invalid encode specification')
    require_new_paths((path,preview,path.with_suffix('.json')))
    a=scene.frame(0);b=scene.frame(duration)
    if a.shape!=(h,w,3) or a.dtype!=np.uint8 or not np.array_equal(a,b):raise ValueError('invalid/nonperiodic scene endpoint')
    with tempfile.TemporaryDirectory(prefix='.opsis-render-',dir=path.parent) as tmp:
        staged=Path(tmp)/'video.webm';still=Path(tmp)/'preview.webp'
        if not cv.imwrite(str(still),a,[cv.IMWRITE_WEBP_QUALITY,94]):raise RuntimeError('preview write failed')
        p=subprocess.Popen(['ffmpeg','-hide_banner','-loglevel','error','-n','-f','rawvideo','-pix_fmt','bgr24','-s',f'{w}x{h}','-r',str(fps),'-i','-','-an','-c:v','libvpx-vp9','-pix_fmt','yuv420p','-b:v','0','-crf','25','-deadline','realtime','-cpu-used','8','-row-mt','1','-threads','3','-g',str(fps*5),str(staged)],stdin=subprocess.PIPE,**({'creationflags':subprocess.CREATE_NEW_PROCESS_GROUP} if os.name=='nt' else {'start_new_session':True}))
        expired=threading.Event()
        def deadline():
            expired.set()
            try:stop_child(p)
            except (OSError,subprocess.TimeoutExpired):
                if p.poll() is None:p.kill()
        watchdog=threading.Timer(timeout,deadline);watchdog.daemon=True;watchdog.start()
        try:
            for i in range(fps*duration):
                if expired.is_set():raise TimeoutError('video encode deadline exceeded')
                frame=scene.frame(i/fps)
                if frame.shape!=(h,w,3) or frame.dtype!=np.uint8:raise ValueError('invalid frame shape/type')
                p.stdin.write(frame.tobytes())
                if i%(fps*5)==0:print(path.stem,i,flush=True)
            p.stdin.close()
            if p.wait()!=0:raise RuntimeError('ffmpeg failed')
            if expired.is_set():raise TimeoutError('video encode deadline exceeded')
        except BaseException as exc:
            if p.poll() is None:stop_child(p)
            p.wait(timeout=10)
            if p.stdin and not p.stdin.closed:
                try:p.stdin.close()
                except OSError:pass # Preserve the original render/validation exception.
            if expired.is_set():raise TimeoutError('video encode deadline exceeded') from exc
            raise
        finally:
            watchdog.cancel();watchdog.join()
        report=validate(staged,w,h,fps,duration)
        publish_outputs(((still,preview),(staged,path)))
        return report
