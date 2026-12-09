import unittest,json,tempfile
from pathlib import Path
import numpy as np
import cv2 as cv
from hydro import BoatPath,WakeField
from rigid import SphereWorld
from volume import Fluid3D,VolumeLoop,opacity
from test_r5 import item
from plate import PlateScene
class R8(unittest.TestCase):
 def wake(self):return WakeField(BoatPath(4,center=(2,2)),duration=4,width=5,length=5)
 def test_path_loop(self):
    p=BoatPath(4);np.testing.assert_allclose(p.sample(0),p.sample(4))
 def test_wake_loop(self):
    w=self.wake();x,z=np.meshgrid(np.linspace(0,5,20),np.linspace(0,5,20));np.testing.assert_allclose(w.wake(x,z,.3),w.wake(x,z,4.3),atol=1e-12)
 def test_wake_direction(self):
    w=self.wake();h,f=w.wake(np.array([3.5,3.5]),np.array([3,1]),0);self.assertEqual(f[0],0);self.assertGreater(f[1],0)
 def test_pose(self):
    pos,R=self.wake().pose(1);np.testing.assert_allclose(R.T@R,np.eye(3),atol=1e-12);self.assertAlmostEqual(np.linalg.det(R),1)
 def test_wake_normals(self):
    w=self.wake();x,z=3.5,1.3;h,n,v=w.sample(x,z,.1);e=1e-4;dx=(w.sample(x+e,z,.1)[0]-w.sample(x-e,z,.1)[0])/(2*e);self.assertAlmostEqual(-n[0]/n[1],dx,places=5)
 def test_collision(self):
    w=SphereWorld([[-.51,2,0],[.51,2,0]],[[1,0,0],[-1,0,0]],[.5,.5],[1,1],gravity=(0,0,0),restitution=1);w.step(.1);np.testing.assert_allclose(w.v[:,0],[-1,1]);self.assertGreaterEqual(np.linalg.norm(w.p[0]-w.p[1]),1)
 def test_momentum(self):
    w=SphereWorld([[-.51,2,0],[.51,2,0]],[[2,0,0],[-1,0,0]],[.5,.5],[2,1],gravity=(0,0,0),restitution=.4);w.step(.1);self.assertAlmostEqual(2*w.v[0,0]+w.v[1,0],3)
 def test_floor(self):
    w=SphereWorld([[0,.51,0]],[[0,-2,0]],[.5],[1],gravity=(0,0,0),restitution=.5);w.step(.1);self.assertGreaterEqual(w.p[0,1],.5);self.assertAlmostEqual(w.v[0,1],1)
 def test_projection(self):
    f=Fluid3D((9,10,11));u=np.random.default_rng(7).normal(size=f.u.shape);self.assertLess(np.abs(f.divergence(f.project(u))).max(),1e-6)
 def test_volume_source(self):
    f=Fluid3D((8,10,12));s=np.zeros(f.shape);s[3,6,6]=1;q=f.step(s);self.assertGreater(q.sum(),0);self.assertTrue(np.all(q>=0));self.assertTrue(np.isfinite(q).all())
 def test_volume_loop(self):
    v=VolumeLoop((8,12,12),16);np.testing.assert_allclose(v.sample(0,3),v.sample(3,3));self.assertFalse(np.allclose(v.sample(0,3),v.sample(1,3)))
 def test_opacity(self):
    self.assertTrue(np.all(opacity(np.ones((8,4,4)),2)>opacity(np.ones((8,4,4)),1)));self.assertTrue(np.all(opacity(np.zeros((8,4,4)))==0))
 def test_scene_integration(self):
    with tempfile.TemporaryDirectory() as d:
      p=Path(d);bg=p/'b.png';mask=p/'m.png';cv.imwrite(str(bg),np.zeros((96,128,3),np.uint8));cv.imwrite(str(mask),np.full((96,128,3),255,np.uint8));r=p/'r.json';r.write_text(json.dumps({'plate':item(bg),'layers':[{'mode':'wave_mesh','shared_depth':True,'pbr':{'base_color':[.1,.3,.5],'roughness':.3},'waves':{'width':3,'length':3},'wake':{'boat':{'center':[1.5,1.5],'radius':.7}},'nx':12,'nz':10,'position':[1.5,.4,3],'focal':75},{'mode':'volume_smoke','mask':item(mask),'grid_shape':[8,12,12],'simulation_frames':16}]}));s=PlateScene(r,128,96,3);a=s.frame(0);self.assertGreater(a.sum(),0);self.assertFalse(np.array_equal(a,s.frame(1)));np.testing.assert_array_equal(a,s.frame(3))
