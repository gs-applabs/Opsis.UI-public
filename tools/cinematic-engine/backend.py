"""Optional backend detection. Missing software is reported, not silently simulated."""
import importlib.util, shutil, json, subprocess, os

def capabilities():
    info={k:bool(shutil.which(k)) for k in ('ffmpeg','ffprobe','blender')}
    for k in ('cv2','numpy','trimesh','torch','diffusers'):info[k]=importlib.util.find_spec(k) is not None
    if info['torch'] and os.environ.get('OPSIS_CPU_ONLY')!='1':
        import torch
        info['cuda']=torch.cuda.is_available()
    else:info['cuda']=False
    info['local_ai_ready']=False # requires selected model files, a real backend, and validated hardware
    return info

def blender_render(blend_file,output_pattern,start,end):
    exe=shutil.which('blender')
    if not exe:raise RuntimeError('Blender executable not installed; no 3D PBR render performed')
    subprocess.run([exe,'-b',str(blend_file),'-o',str(output_pattern),'-F','PNG','-s',str(start),'-e',str(end),'-a'],check=True)
if __name__=='__main__':print(json.dumps(capabilities(),indent=2))
