import unittest,json,tempfile
from pathlib import Path
import numpy as np
import cv2 as cv
from hydro import BoatPath,WakeField,foam_material,hull_transform
from rigid import ContactClip
from volume import lit_projection
from pbr_scene import Material
from plate import PlateScene
from test_r5 import item

class R9(unittest.TestCase):
 def wave(self):return WakeField(BoatPath(4,center=(2,2)),duration=4,width=5,length=5)
 def test_foam(self):
    m=foam_material(self.wave(),0,Material(base_color=(.1,.2,.3),roughness=.2,metallic=.5));self.assertGreater(m.base_texture.max(),.6);self.assertGreater(m.mr_texture[:,:,1].max(),.3);self.assertLess(m.mr_texture[:,:,2].min(),.5)
 def test_foam_loop(self):
    w=self.wave();m=Material();np.testing.assert_allclose(foam_material(w,.3,m).base_texture,foam_material(w,4.3,m).base_texture,atol=1e-12)
 def test_hull_pose(self):
    w=self.wave();p,R=w.pose(.8,.1);v,n=hull_transform([[0,0,0],[0,0,1]],[[0,1,0],[0,1,0]],w,.8,[2,1,3],.5);np.testing.assert_allclose(v[0],p*[-1,-1,1]*.5+[2,1,3]);np.testing.assert_allclose(n[0],R[:,1]*[-1,-1,1]);self.assertAlmostEqual(np.linalg.norm(v[1]-v[0]),.5)
 def clip(self,pingpong=False):return ContactClip(2,[[-.6,2,0],[.6,2,0]],[[1,0,0],[-1,0,0]],[.5,.5],[1,1],gravity=(0,0,0),restitution=1,pingpong=pingpong)
 def test_contact_clip(self):
    c=self.clip();self.assertLess(c.sample(.8)[0,0],c.sample(.2)[0,0]);np.testing.assert_array_equal(c.sample(.8),c.sample(.8));np.testing.assert_array_equal(c.sample(3),c.sample(2))
 def test_contact_pingpong(self):
    c=self.clip(True);np.testing.assert_allclose(c.sample(.4),c.sample(1.6));np.testing.assert_allclose(c.sample(0),c.sample(2))
 def test_volume_shadow(self):
    q=np.ones((8,8,8));a,s,g=lit_projection(q,4,0);b,t,h=lit_projection(q,4,4);np.testing.assert_allclose(a,b);self.assertTrue(np.all(t<s));self.assertGreater(t[0,0],t[-1,0]);self.assertTrue(np.all(g==0))
 def test_volume_emission(self):
    q=np.ones((8,8,8));a,s,g=lit_projection(q,4,2,2);self.assertGreater(g.max(),0);np.testing.assert_allclose(g,a);self.assertTrue(np.all(lit_projection(q*0)[0]==0))
 def test_invalid_volume(self):
    with self.assertRaises(ValueError):lit_projection(np.ones((8,8,8)),-1)
 def test_integrated(self):
    with tempfile.TemporaryDirectory() as d:
      p=Path(d);bg=p/'b.png';mask=p/'m.png';mesh=p/'hull.obj';cv.imwrite(str(bg),np.full((96,128,3),15,np.uint8));cv.imwrite(str(mask),np.full((96,128,3),255,np.uint8));mesh.write_text('v -0.3 0 0\nv 0.3 0 0\nv 0 0.5 0.3\nf 1 2 3\n');r=p/'r.json'
      water={'mode':'wave_mesh','id':'sea','shared_depth':True,'pbr':{'base_color':[.1,.3,.5],'roughness':.3},'waves':{'width':3,'length':3},'wake':{'boat':{'center':[1.5,1.5],'radius':.7}},'foam':True,'nx':12,'nz':10,'position':[1.5,.4,3],'focal':75}
      hull={'mode':'static_mesh','asset':item(mesh),'shared_depth':True,'pbr':{'base_color':[.8,.2,.1]},'hull_of':'sea','focal':75};contact=dict(hull);contact.pop('hull_of');contact.update(contact_body={'clip':'bounce','index':0},position=[0,1,4])
      spec={'plate':item(bg),'contact_clips':{'bounce':{'positions':[[0,.5,0]],'velocities':[[.5,1,0]],'radii':[.2],'masses':[1],'pingpong':True}},'layers':[water,hull,contact,{'mode':'volume_fire','mask':item(mask),'grid_shape':[8,12,12],'simulation_frames':16}]};r.write_text(json.dumps(spec));s=PlateScene(r,128,96,4);a=s.frame(0);b=s.frame(1);self.assertFalse(np.array_equal(a,b));np.testing.assert_array_equal(a,s.frame(4));np.testing.assert_array_equal(a,s.frame(0));self.assertGreater(a.sum(),128*96*3*15)
      spec['layers'][1]['hull_of']='missing';r.write_text(json.dumps(spec));
      with self.assertRaises(ValueError):PlateScene(r,128,96,4)

 def test_refraction_snell(self):
    from hydro import refract_direction
    theta=np.pi/4;d=refract_direction([np.sin(theta),-np.cos(theta),0],[0,1,0],1.5);self.assertAlmostEqual(d[0],np.sin(theta)/1.5);self.assertAlmostEqual(np.linalg.norm(d),1)
 def test_refraction_mask(self):
    from hydro import refract_plate
    y,x=np.mgrid[:48,:64];img=np.stack([(x*17)%256,(y*11)%256,((x+y)*7)%256],-1).astype(np.uint8);mask=np.ones((48,64));mask[:,:20]=0;w=self.wave();a=refract_plate(img,mask,w,0,strength=48);np.testing.assert_array_equal(a[:,:20],img[:,:20]);self.assertFalse(np.array_equal(a[:,20:],img[:,20:]));np.testing.assert_array_equal(a,refract_plate(img,mask,w,4,strength=48));np.testing.assert_array_equal(img,refract_plate(img,mask,w,0,ior=1))
