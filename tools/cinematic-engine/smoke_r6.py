"""Integrated synthetic material + fluid test, not a wallpaper."""
import tempfile,json,time,contextlib,sys
from pathlib import Path
import numpy as np
import cv2 as cv
from test_r5 import fixture,item
from plate import PlateScene
from engine import encode
from quality import technical_report

def run(w,h,d):
    cv.setNumThreads(1);start=time.monotonic();fps=60
    with tempfile.TemporaryDirectory() as tmp:
        r=Path(tmp);f=r/'rig.glb';g=r/'glass.glb';fixture(f);fixture(g,alpha='BLEND',opacity=.42);bg=r/'plate.png';hdr=r/'studio.hdr';mask=r/'mask.png';recipe=r/'recipe.json';out=r/'fixture.webm'
        cv.imwrite(str(bg),np.full((h,w,3),20,np.uint8));a=np.full((32,64,3),.25,np.float32);a[6:13,20:27]=[3,4,8];cv.imwrite(str(hdr),a)
        m=np.zeros((h,w),np.uint8);cv.ellipse(m,(w//2,h//2),(w//8,h//4),0,0,360,255,-1);cv.imwrite(str(mask),m)
        layer={'mode':'animated_glb','asset':item(f),'node':0,'clip_seconds':2,'position':[0,0,0],'scale':.25,'focal':200,'shared_depth':True,'pbr':True,'cycles':max(1,d//2)}
        glass=dict(layer,asset=item(g),position=[.1,.05,-.1])
        recipe.write_text(json.dumps({'plate':item(bg),'environment':{'asset':item(hdr)},'tone_map':True,'layers':[layer,glass,{'mode':'fluid_smoke','mask':item(mask),'grid_width':64,'grid_height':48,'simulation_frames':48,'opacity':.3}]}))
        scene=PlateScene(recipe,w,h,d)
        with contextlib.redirect_stdout(sys.stderr):report=technical_report(out,w,h,fps,d,encode(scene,out,w,h,fps,d))
        report.update(fixture='synthetic skinned GLB with BLEND/OPAQUE and HDR, 2D fluid mask',elapsedSeconds=round(time.monotonic()-start,2),wallpaperApproved=False);return report
if __name__=='__main__':
    import sys
    w,h,d=map(int,sys.argv[1:]);print(json.dumps(run(w,h,d),indent=2))
