import unittest,tempfile
from pathlib import Path
import numpy as np
from pbr_scene import Material,PBRScene,material_alpha,mapped_normal,srgb_to_linear,linear_to_srgb
from gltf_pbr import GLBPBR
from test_r5 import fixture

class R6Tests(unittest.TestCase):
 def scene(self,items):
    s=PBRScene(64,64,40,shadow_size=64,light=(0,0,1))
    for z,mat in items:s.add([[-1,-1,z],[1,-1,z],[0,1,z]],[[0,1,2]],mat,[[0,0],[1,0],[.5,1]])
    return s.render(np.zeros((64,64,3),np.uint8))
 def glow(self,rgb,mode='BLEND',a=.5,**kw):return Material(base_color=(0,0,0),emissive=rgb,alpha_mode=mode,opacity=a,**kw)
 def test_blend_linear(self):
    im,z=self.scene([(3,self.glow((1,0,0)))]);self.assertAlmostEqual(int(im[32,32,2]),188,delta=1);self.assertTrue(np.isinf(z[32,32]))
 def test_blend_order(self):
    a=(2,self.glow((1,0,0)));b=(3,self.glow((0,0,1)));i,_=self.scene([a,b]);j,_=self.scene([b,a]);self.assertTrue(np.array_equal(i,j));self.assertAlmostEqual(int(i[32,32,0]),137,delta=1);self.assertAlmostEqual(int(i[32,32,2]),188,delta=1)
 def test_opaque_occludes_blend(self):
    i,z=self.scene([(2,self.glow((0,1,0),'OPAQUE')),(3,self.glow((1,0,0)))]);self.assertEqual(tuple(i[32,32]),(0,255,0));self.assertAlmostEqual(z[32,32],2)
 def test_alpha_mask_hole(self):
    i,z=self.scene([(2,self.glow((0,1,0),'MASK',.1)),(3,self.glow((1,0,0),'OPAQUE'))]);self.assertEqual(tuple(i[32,32]),(0,0,255));self.assertAlmostEqual(z[32,32],3)
 def test_alpha_mask_shadow(self):
    s=PBRScene(64,64,40,shadow_size=64);s.add([[-1,-1,2],[1,-1,2],[0,1,2]],[[0,1,2]],self.glow((1,1,1),'MASK',0));self.assertTrue(np.isinf(s.shadow_map()[0]).all())
 def test_translucent_shadow_not_opaque(self):
    s=PBRScene(64,64,40,shadow_size=64);s.add([[-1,-1,2],[1,-1,2],[0,1,2]],[[0,1,2]],self.glow((1,1,1)));self.assertTrue(np.isinf(s.shadow_map()[0]).all())
 def test_alpha_texture_factor(self):
    a=Material(alpha_mode='BLEND',opacity=.5,alpha_texture=np.full((2,2,1),.4));self.assertTrue(np.allclose(material_alpha(a,np.array([[.2,.3],[.5,.9]])),.2))
 def test_normal_map(self):
    p=np.array([[0,0,2],[1,0,2],[0,1,2]]);uv=np.array([[0,0],[1,0],[0,1]]);n=np.array([[0,0,1.]])
    self.assertTrue(np.allclose(mapped_normal(Material(normal_texture=np.array([[[1.,.5,.5]]])),n,[[.5,.5]],p,uv),[[1,0,0]]))
    self.assertTrue(np.allclose(mapped_normal(Material(normal_texture=np.array([[[.5,.5,1.]]])),n,[[.5,.5]],p,uv),n))
 def test_emissive_texture(self):
    im,_=self.scene([(3,self.glow((1,1,1),'OPAQUE',emissive_texture=np.array([[[1.,0.,0.]]])))]);self.assertEqual(tuple(im[32,32]),(0,0,255))
 def test_glb_alpha_import(self):
    with tempfile.TemporaryDirectory() as d:
        f=Path(d)/'a.glb';fixture(f,alpha='BLEND');g=GLBPBR(f);m=g.surface(0,0)[2];self.assertEqual(m.alpha_mode,'BLEND');self.assertTrue(np.all(m.alpha_texture==1))
 def test_alpha_factor_validation(self):
    with self.assertRaises(ValueError):Material(alpha_mode='MASK',opacity=1.1)
    with self.assertRaises(ValueError):Material(alpha_texture=np.ones((2,2,3)))
 def test_occlusion_strength(self):
    def shade(strength):return self.scene([(3,Material(base_color=(1,1,1),occlusion_texture=np.zeros((1,1,3)),occlusion_strength=strength))])[0][32,32].sum()
    self.assertGreater(shade(0),shade(1))
if __name__=='__main__':unittest.main()

class FluidTests(unittest.TestCase):
 def test_projection(self):
    from fluid import Fluid2D
    f=Fluid2D(32,24);v=np.random.default_rng(42).normal(size=f.u.shape).astype(np.float32);self.assertLess(np.linalg.norm(f.divergence(f.project(v))),1e-5*np.linalg.norm(f.divergence(v)))
 def test_uniform_advection(self):
    from fluid import Fluid2D
    f=Fluid2D(24,16);f.u[:]=[2,1];self.assertTrue(np.allclose(f.advect(np.ones_like(f.density)),1))
 def test_smoke_buoyancy(self):
    from fluid import Fluid2D
    f=Fluid2D(32,24);s=np.zeros_like(f.density);s[18:21,14:18]=1
    for _ in range(20):f.step(s)
    self.assertTrue(np.isfinite(f.density).all());self.assertGreater(f.density.sum(),0);self.assertLess(f.u[:,:,1].mean(),0)
 def test_loop_periodic(self):
    from fluid import SmokeLoop
    f=SmokeLoop(32,24,24,4);self.assertTrue(np.array_equal(f.sample(0,30),f.sample(30,30)));self.assertFalse(np.array_equal(f.sample(0,30),f.sample(15,30)))
 def test_loop_deterministic(self):
    from fluid import SmokeLoop
    self.assertTrue(np.array_equal(SmokeLoop(24,16,16,2).cache,SmokeLoop(24,16,16,2).cache))
