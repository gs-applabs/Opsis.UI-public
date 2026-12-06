import unittest,tempfile
from pathlib import Path
import numpy as np
import cv2
from engine import sprite,masked_flow,perspective,load_mesh,render_mesh,encode
from scenes import SCENES
class EngineTests(unittest.TestCase):
 def test_perspective(self):
  _,a=perspective((1,2,10),200,(320,180));_,b=perspective((1,2,5),200,(320,180));self.assertEqual(b,2*a)
 def test_premul(self):
  d=np.zeros((32,32,3),np.uint8);a=np.zeros((12,12,4),np.uint8);a[:,:,:3]=255;a[4:8,4:8,3]=255;sprite(d,a,(16,16));self.assertEqual(d[0].sum(),0);self.assertEqual(d[16,16].tolist(),[255,255,255])
 def test_mask(self):
  d=np.arange(100,dtype=np.uint8).reshape(10,10);d=np.stack([d]*3,-1);y,x=np.mgrid[:10,:10].astype(np.float32);m=np.zeros((10,10),np.float32);m[4:6,4:6]=1;q=masked_flow(d,m,x+1,y);self.assertTrue(np.array_equal(q[m==0],d[m==0]));self.assertFalse(np.array_equal(q[m==1],d[m==1]))
 def test_glb_and_depth(self):
  import trimesh
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'box.glb';m=trimesh.creation.box(extents=(1,1,1));m.apply_translation((0,0,4));m.export(p);v,f=load_mesh(p);rgba,z=render_mesh(v,f,128,96,100);self.assertGreater(int(np.count_nonzero(rgba[:,:,3])),100);self.assertAlmostEqual(float(z[48,64]),3.5,places=3)
 def test_depth_order(self):
  v=np.array([[-1,-1,3],[1,-1,3],[0,1,3],[-1,-1,5],[1,-1,5],[0,1,5]],float);f=np.array([[0,1,2],[3,4,5]]);a,z=render_mesh(v,f,128,96,80);b,z2=render_mesh(v,f[::-1],128,96,80);self.assertTrue(np.array_equal(a,b));self.assertAlmostEqual(float(z[48,64]),3,places=4)
 def test_scene_loop_and_motion(self):
  for name,typ in SCENES.items():
   with self.subTest(scene=name):
    s=typ(640,360,30);a=s.frame(0);b=s.frame(30);c=s.frame(7);self.assertTrue(np.array_equal(a,b));self.assertGreater(np.mean(np.abs(a.astype(float)-c)),.01)
 def test_plate_recipe(self):
  import json,hashlib
  from plate import PlateScene
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);rng=np.random.default_rng(42);a=rng.integers(0,255,(64,128,3),dtype=np.uint8);m=np.zeros((64,128,3),np.uint8);m[32:]=255
   def item(name,img):
    p=root/name;cv2.imwrite(str(p),img);return {'path':name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'license':'original-test','provenance':'synthetic fixture'}
   spec={'plate':item('plate.png',a),'layers':[{'mode':'water','mask':item('mask.png',m),'amplitude':4,'cycles':3}]};p=root/'scene.json';p.write_text(json.dumps(spec));s=PlateScene(p,128,64,30)
   self.assertTrue(np.array_equal(s.frame(0),s.frame(30)));self.assertTrue(np.array_equal(s.frame(7)[:32],a[:32]));self.assertFalse(np.array_equal(s.frame(7)[32:],a[32:]))
   spec['plate']['sha256']='0'*64;p.write_text(json.dumps(spec));self.assertRaises(ValueError,PlateScene,p,128,64,30)
 def test_backend(self):
  from backend import capabilities
  c=capabilities();self.assertTrue(c['ffmpeg'] and c['ffprobe']);self.assertFalse(c['local_ai_ready'])
if __name__=='__main__':unittest.main(verbosity=2)
