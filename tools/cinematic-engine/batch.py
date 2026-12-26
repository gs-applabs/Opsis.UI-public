from pathlib import Path
import argparse,json
from contextlib import nullcontext
from engine import encode
from quality import technical_report
from scenes import SCENES
def write_report(path,report):
 with path.open('x',encoding='utf-8') as f:f.write(json.dumps(report,indent=2))
p=argparse.ArgumentParser();p.add_argument('--scene',choices=list(SCENES)+['all'],default='all');p.add_argument('--recipe',type=Path);p.add_argument('--production-manifest',type=Path);p.add_argument('--production-manifest-sha256');p.add_argument('--output',type=Path,required=True);p.add_argument('--preview',action='store_true');p.add_argument('--width',type=int,default=1920);p.add_argument('--height',type=int,default=1080);p.add_argument('--fps',type=int,default=60);p.add_argument('--duration',type=int,default=30);a=p.parse_args();a.output.mkdir(exist_ok=True,parents=True)
if bool(a.production_manifest)!=bool(a.production_manifest_sha256) or (a.production_manifest and not a.recipe):
 p.error('production requires recipe, manifest and external SHA256')
if a.production_manifest and (a.preview or (a.width,a.height) not in ((1920,1080),(3840,2160)) or a.fps!=60 or not 30<=a.duration<=60):
 p.error('production candidate requires FHD/UHD60, 30–60s, full render')
if a.recipe:
 if a.production_manifest:
  from production_snapshot import snapshot
  inputs=snapshot(a.recipe,a.production_manifest,a.production_manifest_sha256,a.output)
 else:inputs=nullcontext((a.recipe,None))
 with inputs as (recipe,source_receipt):
  from plate import PlateScene
  scene=PlateScene(recipe,a.width,a.height,a.duration);path=a.output/f'OPSIS-Cinematic-{source_receipt["sceneId"] if source_receipt else a.recipe.stem}.webm'
  period=None
  if source_receipt:
   from production_temporal import require_recipe_period,screen_candidate
   period=require_recipe_period(scene.spec,a.duration)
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
    if source_receipt:
     report.update(source_receipt)
     report.update(screen_candidate(staged,a.width,a.height,a.fps,a.duration,period))
    write_report(staged.with_suffix('.json'),report)
  if not a.preview:print('verified',path,flush=True)
  raise SystemExit(0)
for name,typ in SCENES.items():
 if a.scene not in ['all',name]:continue
 scene=typ(a.width,a.height,a.duration)
 path=a.output/f'OPSIS-Cinematic-{name}.webm'
 from recipe_publication import staged_recipe
 with staged_recipe(path,a.preview) as staged:
  if a.preview:
   import cv2
   if not cv2.imwrite(str(staged.with_suffix('.jpg')),scene.frame(7.5)):raise RuntimeError('preview write failed')
  else:
   report=technical_report(staged,a.width,a.height,a.fps,a.duration,encode(scene,staged,a.width,a.height,a.fps,a.duration))
   write_report(staged.with_suffix('.json'),report)
 if not a.preview:print('verified',path,flush=True)
