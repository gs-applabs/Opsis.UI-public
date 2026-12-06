"""Integrated synthetic R9 video test, not a production wallpaper."""
import argparse,json,tempfile,time
from pathlib import Path
import cv2 as cv
import numpy as np
from test_r5 import item
from plate import PlateScene
from engine import encode
from quality import technical_report

def run(w,h,d,output):
    start=time.monotonic();cv.setNumThreads(1)
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp);bg=p/'b.png';mask=p/'m.png';mesh=p/'hull.obj';recipe=p/'recipe.json';cv.imwrite(str(bg),np.full((h,w,3),20,np.uint8));m=np.zeros((h,w),np.uint8);cv.ellipse(m,(w//2,h//2),(w//24,h//18),0,0,360,255,-1);cv.imwrite(str(mask),m);mesh.write_text('v -0.3 0 0\nv 0.3 0 0\nv 0 0.5 0.3\nf 1 2 3\n')
        water={'mode':'wave_mesh','id':'sea','shared_depth':True,'pbr':{'base_color':[.1,.3,.5],'roughness':.3},'waves':{'width':3,'length':3},'wake':{'boat':{'center':[1.5,1.5],'radius':.7}},'foam':True,'nx':8,'nz':7,'position':[1.5,.4,3],'focal':240}
        hull={'mode':'static_mesh','asset':item(mesh),'shared_depth':True,'pbr':{'base_color':[.8,.2,.1]},'hull_of':'sea','focal':240};contact=dict(hull);contact.pop('hull_of');contact.update(contact_body={'clip':'bounce','index':0},position=[0,1,4])
        recipe.write_text(json.dumps({'plate':item(bg),'contact_clips':{'bounce':{'positions':[[0,.5,0]],'velocities':[[.5,1,0]],'radii':[.2],'masses':[1],'pingpong':True}},'layers':[water,hull,contact,{'mode':'water_refraction','mask':item(mask),'strength':24},{'mode':'volume_fire','mask':item(mask),'grid_shape':[8,12,12],'simulation_frames':16}]}));scene=PlateScene(recipe,w,h,d)
        output.mkdir(parents=True,exist_ok=True);out=output/'fixture.webm';report=technical_report(out,w,h,60,d,encode(scene,out,w,h,60,d));report.update(fixture='synthetic R9 wave/foam/hull/contact/refraction/volume emission',elapsedSeconds=round(time.monotonic()-start,2),wallpaperApproved=False);(output/'report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--width',type=int,default=1920);p.add_argument('--height',type=int,default=1080);p.add_argument('--duration',type=int,default=2);p.add_argument('--output',type=Path,required=True);a=p.parse_args();run(a.width,a.height,a.duration,a.output)
