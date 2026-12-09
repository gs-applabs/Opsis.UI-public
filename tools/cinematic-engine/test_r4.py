import unittest,tempfile,json,hashlib
from pathlib import Path
import numpy as np
import cv2 as cv
from pbr_scene import Material,PBRScene,srgb_to_linear,linear_to_srgb,sample,brdf
from atmosphere import Atmosphere

class R4Tests(unittest.TestCase):
 def test_transfer(self):
  x=np.linspace(0,1,100);self.assertTrue(np.allclose(linear_to_srgb(srgb_to_linear(x)),x))
 def test_texture_repeat(self):
  tex=np.arange(12).reshape(2,2,3)/11.;a=np.array([[.25,.75],[.75,.25]])
  self.assertTrue(np.allclose(sample(tex,a),[tex[0,0],tex[1,1]]));self.assertTrue(np.allclose(sample(tex,a+1),sample(tex,a)))
 def test_invalid_material(self):
  for args in ({'roughness':0},{'metallic':1.1},{'base_color':(1,2,1)}):
   with self.assertRaises(ValueError):Material(**args)
 def test_shadow(self):
  # Front-facing plane and off-camera-light-axis occluder. Light points left/up toward camera.
  v=np.array([[-2,-2,5],[2,-2,5],[2,2,5],[-2,2,5]])
  blocker=np.array([[-1.2,-.8,3],[-.4,-.8,3],[-.4,.4,3],[-1.2,.4,3]])
  faces=[[0,1,2],[0,2,3]];bg=np.zeros((100,100,3),np.uint8)
  s=PBRScene(100,100,75,light=(-.7,0,-1),shadow_size=256);s.add(v,faces);a,d=s.render(bg)
  s.add(blocker,faces);b,e=s.render(bg)
  same=(d==e)&np.isfinite(d);self.assertGreater(np.count_nonzero(same&(b.mean(2)<a.mean(2)-20)),10)
 def test_depth_order(self):
  bg=np.zeros((80,100,3),np.uint8);v=np.array([[-1,-1,2],[1,-1,2],[0,1,2]])
  a=PBRScene(100,80,60);b=PBRScene(100,80,60);m=Material(emissive=(.3,0,0));n=Material(emissive=(0,0,.3))
  a.add(v,[[0,1,2]],m);a.add(v+[0,0,1],[[0,1,2]],n);b.add(v+[0,0,1],[[0,1,2]],n);b.add(v,[[0,1,2]],m)
  self.assertTrue(np.array_equal(a.render(bg)[0],b.render(bg)[0]))
 def test_near(self):
  s=PBRScene(100,80,50,.1);s.add([[-.1,-.1,.02],[.3,-.2,1],[0,.3,1]],[[0,1,2]])
  _,d=s.render(np.zeros((80,100,3),np.uint8));self.assertGreater(np.isfinite(d).sum(),10);self.assertGreaterEqual(d.min(),.099999)
 def test_pbr_metal(self):
  base=np.array([[.8,.4,.1]]);n=np.array([[0,0,1.]])
  x=brdf(base,np.array([0.]),np.array([.5]),n,n,n);y=brdf(base,np.array([1.]),np.array([.5]),n,n,n)
  self.assertTrue(np.isfinite(y).all());self.assertFalse(np.allclose(x,y))
 def test_effects(self):
  bg=np.full((64,96,3),50,np.uint8);m=np.zeros((64,96),np.float32);m[5:59,10:85]=1
  for kind in ('smoke','fire','water_surface'):
   a=Atmosphere(96,64,kind);x=a.apply(bg,m,0,30);y=a.apply(bg,m,30,30);z=a.apply(bg,m,3,30)
   self.assertTrue(np.array_equal(x,y),kind);self.assertTrue(np.array_equal(x[m==0],bg[m==0]));self.assertFalse(np.array_equal(x,z),kind)
 def test_plate_integration(self):
  import trimesh
  from plate import PlateScene
  with tempfile.TemporaryDirectory() as d:
   r=Path(d);im=r/'base.png';mask=r/'mask.png';g=r/'box.glb';cv.imwrite(str(im),np.full((96,128,3),25,np.uint8));cv.imwrite(str(mask),np.full((96,128),255,np.uint8));trimesh.creation.box().export(g)
   def item(p):return dict(path=p.name,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),license='original-test',provenance='fixture')
   p=r/'recipe.json';p.write_text(json.dumps({'plate':item(im),'layers':[{'mode':'static_mesh','asset':item(g),'shared_depth':True,'position':[0,0,3],'pbr':{'metallic':.8,'roughness':.3}},{'mode':'smoke','mask':item(mask)}]}));s=PlateScene(p,128,96);a=s.frame(0);self.assertTrue(np.array_equal(a,s.frame(30)));self.assertFalse(np.array_equal(a,s.base))
 def test_texture_render(self):
  s=PBRScene(100,100,70,shadow_size=128);v=[[-1,-1,3],[1,-1,3],[1,1,3],[-1,1,3]];uv=[[0,0],[1,0],[1,1],[0,1]];tex=np.zeros((2,2,3));tex[0,:,0]=1;tex[1,:,2]=1
  s.add(v,[[0,1,2],[0,2,3]],Material(base_texture=tex),uv=uv);b,d=s.render(np.zeros((100,100,3),np.uint8));self.assertTrue(np.any(b[:,:,0]>b[:,:,2]));self.assertTrue(np.any(b[:,:,2]>b[:,:,0]))
 def test_rigid(self):
  from pbr_scene import rigid_transform
  v=np.array([[1.,0,0]]);p,n,off=rigid_transform(v,v,{'axis':[0,0,1],'revolutions':1},np.pi/2);self.assertTrue(np.allclose(p,[[0,1,0]]));self.assertTrue(np.allclose(p,n))
  with self.assertRaises(ValueError):rigid_transform(v,v,{'revolutions':.5},0)
 def test_diagnostics(self):
  from visual_diagnostics import residual_report,alpha_holes
  bg=np.zeros((10,10,3),np.uint8);f=bg.copy();f[2:4,2:4]=255;old=np.ones((10,10));new=np.zeros_like(old);new[2,2]=1
  self.assertEqual(residual_report(f,bg,old,new)['residualPixels'],3)
  a=np.ones((10,10));a[2:4,2:4]=0;self.assertEqual(alpha_holes(a,old)['largestHole'],4)
if __name__=='__main__':unittest.main()
