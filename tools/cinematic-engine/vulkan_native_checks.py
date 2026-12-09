import unittest
import numpy as np
from pbr_scene import PBRScene,Material
from vulkan_raster import render
from test_r32_vulkan import scene
class NativeVulkan(unittest.TestCase):
    def test_real_depth_and_color(self):
        s=scene()
        s.add([[-1,-1,4],[1,-1,4],[0,1,4]],[[0,1,2]],Material(unlit=True,base_color=(0,1,0)))
        bg=np.full((64,64,3),17,np.uint8)
        a,z,r=render(s,bg,"software")
        np.testing.assert_array_equal(a[32,32],[0,0,255]);self.assertAlmostEqual(float(z[32,32]),3,places=4)
        np.testing.assert_array_equal(a[0,0],[17,17,17]);self.assertTrue(np.isinf(z[0,0]))
        self.assertEqual(r["deviceKind"],"software");self.assertFalse(r["physicalGPUCertified"])
        s.meshes.reverse();b,d,_=render(s,bg,"software")
        np.testing.assert_array_equal(a,b);np.testing.assert_allclose(z,d)
    def test_near_clip(self):
        s=PBRScene(64,64,40,near=.5)
        s.add([[-.1,-.1,.1],[.1,-.1,.1],[0,.1,.1]],[[0,1,2]],Material(unlit=True))
        bg=np.full((64,64,3),13,np.uint8)
        a,z,_=render(s,bg,"software");np.testing.assert_array_equal(a,bg);self.assertTrue(np.isinf(z).all())
    def test_linear_to_srgb(self):
        s=scene();s.meshes[0][2].base_color=(.5,.5,.5)
        a,z,_=render(s,np.zeros((64,64,3),np.uint8),"software")
        np.testing.assert_allclose(a[32,32],[188]*3,atol=1)
class NativeTexturedVulkan(unittest.TestCase):
    def test_actual_texture(self):
        from vulkan_textured import render_textured
        from test_r33_texture import fixture
        s=fixture(Material(unlit=True,base_color=(1,1,1),base_texture=np.broadcast_to([.5,0,0],(4,4,3))))
        a,z,r=render_textured(s,np.zeros((64,64,3),np.uint8),"software")
        np.testing.assert_allclose(a[32,32],[0,0,128],atol=1);self.assertAlmostEqual(float(z[32,32]),3,places=4)
    def test_actual_lighting(self):
        from vulkan_textured import render_textured
        from test_r33_texture import fixture
        s=fixture(Material(base_color=(.4,.4,.4),roughness=.8))
        bg=np.zeros((64,64,3),np.uint8)
        a,_,_=render_textured(s,bg,"software");s.light=np.array([0.,0.,1.]);b,_,_=render_textured(s,bg,"software")
        self.assertGreater(int(a[32,32,0]),int(b[32,32,0])+20)
    def test_actual_mipmap(self):
        from vulkan_textured import render_textured
        from test_r33_texture import fixture
        y,x=np.indices((64,64));tex=np.repeat(((x+y)%2)[...,None],3,axis=2)
        s=fixture(Material(unlit=True,base_color=(1,1,1),base_texture=tex,samplers={"base_texture":(10497,10497,9729,9987)}))
        s.meshes[0][3][:]*=32
        a,_,_=render_textured(s,np.zeros((64,64,3),np.uint8),"software")
        np.testing.assert_allclose(a[32,32],[188]*3,atol=2)
class NativeExtendedMaterials(unittest.TestCase):
    def draw(self,mat):
        from vulkan_materials import render_materials
        from test_r34_materials import fixture
        return render_materials(fixture(mat),np.full((64,64,3),17,np.uint8),"software")
    def test_cutout_real_depth(self):
        a,z,_=self.draw(Material(unlit=True,alpha_mode="MASK",alpha_texture=np.zeros((2,2,1))))
        self.assertTrue(np.isinf(z).all());np.testing.assert_array_equal(a,np.full_like(a,17))
        a,z,_=self.draw(Material(unlit=True,alpha_mode="MASK",alpha_texture=np.ones((2,2,1))))
        self.assertAlmostEqual(float(z[32,32]),3,places=4)
    def test_real_emissive_map(self):
        a,_,_=self.draw(Material(base_color=(0,0,0),emissive=(1,1,1),emissive_texture=np.broadcast_to([.5,0,0],(2,2,3)),roughness=1))
        self.assertGreater(int(a[32,32,2]),100);self.assertLess(int(a[32,32,0]),50)
    def test_real_occlusion(self):
        a,_,_=self.draw(Material(base_color=(.4,.4,.4),occlusion_texture=np.ones((2,2,3)),roughness=.9))
        b,_,_=self.draw(Material(base_color=(.4,.4,.4),occlusion_texture=np.zeros((2,2,3)),roughness=.9))
        self.assertGreater(int(a[32,32,0]),int(b[32,32,0]))
    def test_real_normal_map(self):
        a,_,_=self.draw(Material(base_color=(.4,.4,.4),normal_texture=np.broadcast_to([.5,.5,1.],(2,2,3)),roughness=.9))
        b,_,_=self.draw(Material(base_color=(.4,.4,.4),normal_texture=np.broadcast_to([1.,.5,.5],(2,2,3)),roughness=.9))
        self.assertGreater(int(a[32,32,0]),int(b[32,32,0])+15)
class NativeComposite(unittest.TestCase):
    def draw(self,s,bg=None):
        from vulkan_composite import render_composite
        return render_composite(s,np.zeros((64,64,3),np.uint8) if bg is None else bg,"software")
    def test_actual_shadow_and_cutout(self):
        from test_r35_composite import scene,layer
        s=scene();layer(s,4,Material(base_color=(.5,.5,.5),roughness=.9),size=2)
        a,_,_=self.draw(s)
        layer(s,2,Material(unlit=True),x=2,size=.6)
        b,_,r=self.draw(s);self.assertTrue(r["shadows"])
        self.assertGreater(int(a[32,32,0]),int(b[32,32,0])+15)
        s.meshes[1][2].alpha_mode="MASK";s.meshes[1][2].alpha_texture=np.zeros((2,2,1))
        c,_,_=self.draw(s);np.testing.assert_allclose(a[32,32],c[32,32],atol=2)
    def test_actual_linear_blend_and_opaque_depth(self):
        from test_r35_composite import scene,layer
        s=scene();layer(s,4,Material(unlit=True,base_color=(0,0,1)))
        layer(s,2,Material(unlit=True,base_color=(1,0,0),alpha_mode="BLEND",opacity=.5))
        a,z,_=self.draw(s);np.testing.assert_allclose(a[32,32],[188,0,188],atol=2);self.assertAlmostEqual(float(z[32,32]),4,places=4)
        s.meshes.reverse();b,d,_=self.draw(s);np.testing.assert_array_equal(a,b);np.testing.assert_allclose(z,d)
    def test_blend_over_background(self):
        from test_r35_composite import scene,layer
        s=scene();layer(s,3,Material(unlit=True,base_color=(1,1,1),alpha_mode="BLEND",opacity=.5))
        a,z,_=self.draw(s);np.testing.assert_allclose(a[32,32],[188]*3,atol=2);self.assertTrue(np.isinf(z).all())
class NativeR36Renderer(unittest.TestCase):
    def test_hdr_environment_actual(self):
        from environment import Environment
        from renderer_dispatch import render_scene
        from test_r36_renderer import fixture
        m=Material(base_color=(.3,.3,.3),roughness=.8)
        s=fixture(m);bg=np.zeros((64,64,3),np.uint8)
        s.light=np.array([0.,0.,1.])
        a,_,_=render_scene(s,bg,"vulkan-software")
        s.environment=Environment(np.broadcast_to([1.5,.1,.1],(8,16,3)))
        b,_,r=render_scene(s,bg,"vulkan-software")
        self.assertTrue(r["imageBasedLighting"]);self.assertGreater(int(b[32,32,2]),int(a[32,32,2])+20);self.assertGreater(int(b[32,32,2]),int(b[32,32,0])+15)
    def test_imported_tangent_actual(self):
        from renderer_dispatch import render_scene
        from test_r36_renderer import fixture
        m=Material(base_color=(.4,.4,.4),roughness=.9,normal_texture=np.broadcast_to([1.,.5,.5],(2,2,3)),tangents=np.array([[1.,0,0,1]]*3))
        s=fixture(m);s.light=np.array([1.,0,0]);bg=np.zeros((64,64,3),np.uint8)
        a,_,_=render_scene(s,bg,"vulkan-software");m.tangents=np.array([[-1.,0,0,1]]*3)
        b,_,_=render_scene(s,bg,"vulkan-software");self.assertGreater(int(a[32,32,0]),int(b[32,32,0])+20)
    def test_plate_vulkan_wave(self):
        import json,tempfile
        from pathlib import Path
        import cv2 as cv
        from plate import PlateScene
        from test_r5 import item
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);bg=p/"bg.png";cv.imwrite(str(bg),np.zeros((96,128,3),np.uint8))
            layer={"mode":"wave_mesh","shared_depth":True,"pbr":{"base_color":[.1,.3,.5],"roughness":.3},"waves":{"width":3,"length":3},"nx":12,"nz":10,"position":[1.5,.4,3],"focal":75}
            recipe=p/"recipe.json";recipe.write_text(json.dumps({"plate":item(bg),"layers":[layer],"renderer_backend":"vulkan-software"}))
            scene=PlateScene(recipe,128,96,4);im=scene.frame(.5)
            self.assertGreater(im.sum(),0);self.assertEqual(scene.last_renderer_reports[0]["deviceKind"],"software")
class NativeR37Fragments(unittest.TestCase):
    def test_crossing_transparency(self):
        from renderer_dispatch import render_scene
        from test_r37_fragments import crossing
        s=crossing();bg=np.zeros((64,64,3),np.uint8)
        a,z,r=render_scene(s,bg,"vulkan-software",transparency="per-pixel")
        self.assertTrue(np.isinf(z).all())
        np.testing.assert_allclose(a[32,26],[137,0,188],atol=2)
        np.testing.assert_allclose(a[32,38],[188,0,137],atol=2)
        s.meshes.reverse();b,d,_=render_scene(s,bg,"vulkan-software",transparency="per-pixel")
        np.testing.assert_array_equal(a,b);self.assertGreater(r["fragmentBufferBytes"],0)
    def test_real_capacity_overflow(self):
        from renderer_dispatch import render_scene
        from test_r37_fragments import crossing
        with self.assertRaisesRegex(RuntimeError,"capacity"):render_scene(crossing(),np.zeros((64,64,3),np.uint8),"vulkan-software",transparency="per-pixel",capacity=1)
class NativeR38Tiles(unittest.TestCase):
    def test_scissor_band_equivalence(self):
        from vulkan_composite import render_composite
        from test_r37_fragments import crossing
        s=crossing();bg=np.full((64,64,3),23,np.uint8)
        a,z,_=render_composite(s,bg,"software",transparency="per-pixel")
        b,d,r=render_composite(s,bg,"software",transparency="per-pixel",tile_rows=7)
        np.testing.assert_array_equal(a,b);np.testing.assert_allclose(z,d)
        self.assertEqual(r["fragmentTileCount"],10);self.assertEqual(r["fragmentTileRows"],7)
    def test_actual_4k_default_capacity(self):
        from vulkan_composite import render_composite
        s=PBRScene(3840,2160,240,shadow_size=64)
        # Small transparent rectangle, with background-only bands to exercise empty-band skipping.
        s.add([[-1,-1,3],[1,-1,3],[1,1,3],[-1,1,3]],[[0,1,2],[0,2,3]],Material(unlit=True,base_color=(1,0,0),alpha_mode="BLEND",opacity=.5))
        bg=np.zeros((2160,3840,3),np.uint8)
        a,z,r=render_composite(s,bg,"software",transparency="per-pixel")
        self.assertEqual(a.shape,bg.shape);self.assertEqual(r["fragmentCapacity"],8)
        self.assertGreater(r["fragmentTileCount"],1);self.assertLessEqual(r["fragmentBufferBytes"],16*1024**2)
        np.testing.assert_allclose(a[1080,1920],[0,0,188],atol=2)
        np.testing.assert_array_equal(a[0,0],[0,0,0]);self.assertTrue(np.isinf(z).all())
class NativeR39IOR(unittest.TestCase):
    def test_actual_ior(self):
        from renderer_dispatch import render_scene
        s=PBRScene(64,64,40,light=(0,0,-1),shadow_size=64)
        m=Material(ior=1,base_color=(0,0,0),roughness=.5)
        s.add([[-1,-1,3],[1,-1,3],[0,1,3]],[[0,1,2]],m)
        bg=np.zeros((64,64,3),np.uint8);a,_,_=render_scene(s,bg,"vulkan-software");m.ior=2.42;b,_,_=render_scene(s,bg,"vulkan-software")
        self.assertGreater(int(b[32,32,0]),int(a[32,32,0])+10)
class NativeR40Specular(unittest.TestCase):
    def test_colored_specular(self):
        from renderer_dispatch import render_scene
        s=PBRScene(64,64,40,light=(0,0,-1),shadow_size=64)
        m=Material(base_color=(0,0,0),roughness=.5,specular_factor=0)
        s.add([[-1,-1,3],[1,-1,3],[0,1,3]],[[0,1,2]],m)
        bg=np.zeros((64,64,3),np.uint8);a,_,_=render_scene(s,bg,"vulkan-software")
        m.specular_factor=1;m.specular_color=(3,0,0);b,_,_=render_scene(s,bg,"vulkan-software")
        self.assertGreater(int(b[32,32,2]),int(a[32,32,2])+10);self.assertLessEqual(int(b[32,32,0]),1)
class NativeR42SpecularMaps(unittest.TestCase):
    def test_real_texture_strength_and_color(self):
        from renderer_dispatch import render_scene
        s=PBRScene(64,64,40,light=(0,0,-1),shadow_size=64)
        m=Material(base_color=(0,0,0),roughness=.5,specular_texture=np.zeros((1,1,1)),specular_color_texture=np.array([[[1.,0,0]]]))
        s.add([[-1,-1,3],[1,-1,3],[0,1,3]],[[0,1,2]],m,[[0,0],[1,0],[.5,1]])
        bg=np.zeros((64,64,3),np.uint8)
        a,_,_=render_scene(s,bg,"vulkan-software");m.specular_texture[:]=1;b,_,_=render_scene(s,bg,"vulkan-software")
        self.assertGreater(int(b[32,32,2]),int(a[32,32,2])+10);self.assertLessEqual(int(b[32,32,0]),1)
    def test_real_independent_uv(self):
        from renderer_dispatch import render_scene
        s=PBRScene(64,64,40,light=(0,0,-1),shadow_size=64)
        m=Material(base_color=(0,0,0),roughness=.5,specular_texture=np.array([[[0.],[1.]]]),texture_uv_sets={"specular_texture":1},samplers={"specular_texture":(33071,33071,9728)})
        uv=np.array([[.25,.5,.75,.5]]*3)
        s.add([[-1,-1,3],[1,-1,3],[0,1,3]],[[0,1,2]],m,uv)
        bg=np.zeros((64,64,3),np.uint8);a,_,_=render_scene(s,bg,"vulkan-software")
        s.meshes[0][3][:,2]=.25;b,_,_=render_scene(s,bg,"vulkan-software")
        self.assertGreater(int(a[32,32,0]),int(b[32,32,0])+10)
if __name__=="__main__":unittest.main(verbosity=2)
