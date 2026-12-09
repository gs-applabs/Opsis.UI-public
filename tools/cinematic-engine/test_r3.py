import unittest,tempfile,json,hashlib
from pathlib import Path
import numpy as np
import cv2
from depth_scene import DepthScene,clip_near

class R3Tests(unittest.TestCase):
 def test_near_clip(self):
  p=np.array([[-.1,-.1,.01],[.4,-.2,1],[0,.4,1.]])
  q=clip_near(p,.1);self.assertEqual(q.shape,(4,3));self.assertTrue(np.all(q[:,2]>=.1));self.assertEqual(int(np.count_nonzero(q[:,2]==.1)),2)
  s=DepthScene(128,96,60,.1);s.add(p,[[0,1,2]]);self.assertGreater(np.count_nonzero(s.rgba[:,:,3]),100);self.assertGreaterEqual(float(s.depth.min()),.099999)
 def test_fully_behind(self):
  s=DepthScene(128,96,60,.1);s.add([[-1,-1,.01],[1,-1,.02],[0,1,-1]],[[0,1,2]]);self.assertEqual(s.rgba.sum(),0)
 def test_shared_depth_order(self):
  tri=np.array([[-1,-1,0],[1,-1,0],[0,1,0.]])
  a=DepthScene(128,96,80);b=DepthScene(128,96,80)
  near=(tri+[0,0,2],[[0,1,2]],(255,0,0));far=(tri+[0,0,4],[[0,1,2]],(0,0,255))
  a.add(*near);a.add(*far);b.add(*far);b.add(*near)
  self.assertTrue(np.array_equal(a.rgba,b.rgba));self.assertAlmostEqual(a.depth[48,64],2);self.assertGreater(a.rgba[48,64,0],100)
 def test_holdout(self):
  s=DepthScene(128,96,80);m=np.zeros((96,128),np.float32);m[:,:64]=1
  s.add([[-1,-1,2],[1,-1,2],[0,1,2]],[[0,1,2]],occlusion=m)
  self.assertEqual(s.rgba[:,:64,3].sum(),0);self.assertGreater(s.rgba[:,64:,3].sum(),0)
 def test_plate_shared_mesh(self):
  import trimesh
  from plate import PlateScene
  with tempfile.TemporaryDirectory() as d:
   r=Path(d);im=r/'base.png';cv2.imwrite(str(im),np.zeros((96,128,3),np.uint8));g=r/'box.glb';trimesh.creation.box().export(g)
   def item(p):return {'path':p.name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'license':'original-test','provenance':'local fixture'}
   spec={'plate':item(im),'layers':[{'mode':'static_mesh','asset':item(g),'shared_depth':True,'position':[0,0,z],'color':c,'focal':80} for z,c in [(2,[255,0,0]),(4,[0,0,255])]]};p=r/'recipe.json';p.write_text(json.dumps(spec));a=PlateScene(p,128,96).frame(0)
   spec['layers'].reverse();p.write_text(json.dumps(spec));b=PlateScene(p,128,96).frame(0);self.assertTrue(np.array_equal(a,b));self.assertGreater(a[48,64,0],100)
   spec['layers'][0]['focal']=90;p.write_text(json.dumps(spec));self.assertRaises(ValueError,PlateScene(p,128,96).frame,0)
 def test_invalid_mesh(self):
  s=DepthScene(128,96,80);self.assertRaises(ValueError,s.add,[[0,0,2]],[[0,1,2]])

class QualityTests(unittest.TestCase):
 def test_cadence_rejects_duplicate_and_gap(self):
  from quality import cadence
  self.assertEqual(cadence([0,.017,.033,.05],60,4)['timestampCount'],4)
  for p in ([0,.017,.017,.05],[0,.017,.067,.083],[0,.017,.033]):self.assertRaises(ValueError,cadence,p,60,4)
 def test_seam_metrics(self):
  from quality import seam_metrics
  a=np.zeros((4,4,3),np.uint8);b=a+1;c=a+20;d=a+21
  self.assertEqual(seam_metrics(a,b,c,d)['seamToAdjacentRatio'],21)
  self.assertTrue(seam_metrics(a,b,c,d)['manualVisualReviewRequired'])
if __name__=='__main__':unittest.main(verbosity=2)
