"""Short integrated FHD synthetic fixture, not a wallpaper or quality approval."""
import tempfile,json,time
from pathlib import Path
import numpy as np
import cv2 as cv
from test_r5 import fixture,item
from plate import PlateScene
from engine import encode
from quality import technical_report

def run():
    cv.setNumThreads(1);start=time.monotonic();w,h,fps,d=1920,1080,60,2
    with tempfile.TemporaryDirectory() as tmp:
        r=Path(tmp);f=r/'rig.glb';fixture(f);bg=r/'plate.png';hdr=r/'studio.hdr';recipe=r/'recipe.json';out=r/'fixture.webm'
        cv.imwrite(str(bg),np.full((h,w,3),20,np.uint8));a=np.full((32,64,3),.25,np.float32);a[6:13,20:27]=[3,4,8];cv.imwrite(str(hdr),a)
        recipe.write_text(json.dumps({'plate':item(bg),'environment':{'asset':item(hdr)},'tone_map':True,'layers':[{'mode':'animated_glb','asset':item(f),'node':0,'clip_seconds':2,'position':[0,0,0],'scale':.25,'focal':200,'shared_depth':True,'pbr':True}]}))
        scene=PlateScene(recipe,w,h,d);report=technical_report(out,w,h,fps,d,encode(scene,out,w,h,fps,d));report['fixture']='locally constructed multi-primitive textured skinned model and HDR map';report['elapsedSeconds']=round(time.monotonic()-start,2);report['wallpaperApproved']=False;return report
if __name__=='__main__':print(json.dumps(run(),indent=2))
