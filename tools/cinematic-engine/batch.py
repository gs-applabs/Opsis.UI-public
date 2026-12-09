from pathlib import Path
import argparse,json
from engine import encode
from safe_runner import require_new_paths
from quality import technical_report
from scenes import SCENES
def write_report(path,report):
 with path.open('x',encoding='utf-8') as f:f.write(json.dumps(report,indent=2))
p=argparse.ArgumentParser();p.add_argument('--scene',choices=list(SCENES)+['all'],default='all');p.add_argument('--recipe',type=Path);p.add_argument('--output',type=Path,required=True);p.add_argument('--preview',action='store_true');p.add_argument('--width',type=int,default=1920);p.add_argument('--height',type=int,default=1080);p.add_argument('--fps',type=int,default=60);p.add_argument('--duration',type=int,default=30);a=p.parse_args();a.output.mkdir(exist_ok=True,parents=True)
if a.recipe:
 from plate import PlateScene
 scene=PlateScene(a.recipe,a.width,a.height,a.duration);path=a.output/f'OPSIS-Cinematic-{a.recipe.stem}.webm'
 from recipe_publication import staged_recipe
 with staged_recipe(path,a.preview) as staged:
  with scene.render_session():
   if a.preview:
    import cv2
    if not cv2.imwrite(str(staged.with_suffix('.jpg')),scene.frame(7.5)):raise RuntimeError('preview write failed')
   else:
    report=technical_report(staged,a.width,a.height,a.fps,a.duration,encode(scene,staged,a.width,a.height,a.fps,a.duration))
    if any(layer['mode']=='motion_fields' for layer in scene.layers):
     report.update({'motionFields':True,'frameProvenance':'photographic-plate-motion','aiInference':False,'approved':False,'installerEligible':False,'manualVisualReviewRequired':True})
    if scene.renderer_persistent_device or scene.renderer_reuse_materials:
     report.update({'persistentVulkanDeviceRequested':scene.renderer_persistent_device,'frameMaterialReuseRequested':scene.renderer_reuse_materials,'persistentCacheBudgetMiB':scene.renderer_persistent_cache_mib,'smartAdmissionRequested':scene.renderer_smart_admission,'pipelineReuseRequested':scene.renderer_reuse_pipelines,'approved':False,'installerEligible':False,'manualVisualReviewRequired':True})
  if not a.preview:
   write_report(staged.with_suffix('.json'),report)
 if not a.preview:print('verified',path,flush=True)
 raise SystemExit(0)
for name,typ in SCENES.items():
 if a.scene not in ['all',name]:continue
 scene=typ(a.width,a.height,a.duration)
 path=a.output/f'OPSIS-Cinematic-{name}.webm'
 if a.preview:
  import cv2;require_new_paths((path.with_suffix('.jpg'),));cv2.imwrite(str(path.with_suffix('.jpg')),scene.frame(7.5));continue
 report=technical_report(path,a.width,a.height,a.fps,a.duration,encode(scene,path,a.width,a.height,a.fps,a.duration));write_report(path.with_suffix('.json'),report);print('verified',path,flush=True)
