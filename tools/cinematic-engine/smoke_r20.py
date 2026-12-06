"""R20 current-revision full-duration technical fixture (not production media)."""
import argparse,json,tempfile,time
from pathlib import Path
import cv2 as cv
import numpy as np
from test_r5 import item
from plate import PlateScene
from engine import encode
from quality import technical_report
from safe_runner import require_new_paths

def run(w,h,d,out):
    cv.setNumThreads(1);start=time.monotonic()
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp);bg=p/'b.png';mask=p/'m.png';mesh=p/'hull.obj';recipe=p/'recipe.json'
        image=np.full((h,w,3),20,np.uint8)
        m=np.zeros((h,w),np.uint8)
        cv.ellipse(m,(w//2,h//2),(w//24,h//18),0,0,360,255,-1)
        # Pattern ensures refraction actually changes a background.
        for x in range(w//2-w//24,w//2+w//24,12):
            cv.line(image,(x,h//2-h//18),(x,h//2+h//18),(65,95,125),3)
        if not cv.imwrite(str(bg),image) or not cv.imwrite(str(mask),m):raise RuntimeError('fixture image write failed')
        del image,m
        mesh.write_text('v -0.3 0 0\nv 0.3 0 0\nv 0 0.5 0.3\nf 1 2 3\n')
        water={'mode':'wave_mesh','id':'sea','shared_depth':True,'pbr':{'base_color':[.1,.3,.5],'roughness':.3},'waves':{'width':3,'length':3},'wake':{'boat':{'center':[1.5,1.5],'radius':.7}},'foam':True,'nx':8,'nz':7,'position':[1.5,.4,3],'focal':240}
        hull={'mode':'static_mesh','asset':item(mesh),'shared_depth':True,'pbr':{'base_color':[.8,.2,.1]},'hull_of':'sea','focal':240}
        contact=dict(hull);contact.pop('hull_of');contact.update(contact_body={'clip':'bounce','index':0},position=[0,1,4])
        recipe.write_text(json.dumps({'plate':item(bg),'contact_clips':{'bounce':{'positions':[[0,.5,0]],'velocities':[[.5,1,0]],'radii':[.2],'masses':[1],'pingpong':True}},'layers':[water,hull,contact,{'mode':'glass_slab','mask':item(mask)},{'mode':'combustion','mask':item(mask),'grid_shape':[8,12,12],'simulation_frames':16}]}))
        scene=PlateScene(recipe,w,h,d)
        video=out/'fixture.webm'
        report=technical_report(video,w,h,60,d,encode(scene,video,w,h,60,d))
        report.update(fixture='R20 synthetic wave/hull/contact/planar slab/combustion',elapsedSeconds=round(time.monotonic()-start,2),wallpaperApproved=False)
        with (out/'report.json').open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
        print(json.dumps(report,indent=2))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--width',type=int,default=3840);a.add_argument('--height',type=int,default=2160);a.add_argument('--duration',type=int,default=30);a.add_argument('--output',type=Path,required=True);v=a.parse_args();run(v.width,v.height,v.duration,v.output)
