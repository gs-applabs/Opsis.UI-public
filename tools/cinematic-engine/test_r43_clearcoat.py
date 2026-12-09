import unittest,tempfile
from pathlib import Path
import numpy as np
from pbr_scene import Material,PBRScene,mapped_normal
from gltf_pbr import GLBPBR
from test_r40_specular import spec_fixture

class R43ClearcoatIntegration(unittest.TestCase):
    def test_glb_all_maps(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"coat.glb"
            spec_fixture(p,{"KHR_materials_clearcoat":{"clearcoatFactor":.6,"clearcoatRoughnessFactor":.4,"clearcoatTexture":{"index":0},"clearcoatRoughnessTexture":{"index":0},"clearcoatNormalTexture":{"index":0,"scale":.7}}})
            m=GLBPBR(p).surface(0,0)[2]
            self.assertEqual(m.clearcoat_factor,.6);self.assertEqual(m.clearcoat_roughness,.4);self.assertEqual(m.clearcoat_normal_scale,.7)
            for k in ("clearcoat_texture","clearcoat_roughness_texture","clearcoat_normal_texture"):self.assertEqual(getattr(m,k).shape,(4,4,3))
    def test_invalid_glb(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"coat.glb"
            for ext in ({"KHR_materials_clearcoat":{"clearcoatFactor":2}},{"KHR_materials_clearcoat":{"clearcoatTexture":{"index":-1}}},{"KHR_materials_clearcoat":{},"KHR_materials_unlit":{}}):
                spec_fixture(p,ext)
                with self.assertRaises(ValueError):GLBPBR(p).surface(0,0)
    def test_clearcoat_normal_independent(self):
        m=Material(clearcoat_factor=1,normal_texture=np.array([[[1.,.5,.5]]]),clearcoat_normal_texture=np.array([[[.5,.5,1.]]]))
        n=np.array([[0,0,-1.]])
        p=np.array([[-1,-1,3],[1,-1,3],[0,1,3]]);uv=np.array([[0,0],[1,0],[.5,1]])
        a=mapped_normal(m,n,[[.5,.5]],p,uv)
        b=mapped_normal(m,n,[[.5,.5]],p,uv,slot="clearcoat_normal_texture",scale=1)
        np.testing.assert_allclose(b,n);self.assertFalse(np.allclose(a,b))
    def test_real_frame(self):
        s=PBRScene(64,64,40,light=(0,0,-1),shadow_size=64)
        m=Material(base_color=(0,0,0),specular_factor=0,clearcoat_factor=1,clearcoat_roughness=.4,clearcoat_texture=np.zeros((1,1,3)))
        s.add([[-1,-1,3],[1,-1,3],[0,1,3]],[[0,1,2]],m,[[0,0],[1,0],[.5,1]])
        bg=np.zeros((64,64,3),np.uint8);a,_=s.render(bg)
        m.clearcoat_texture[:,:,0]=1;b,_=s.render(bg)
        self.assertGreater(int(b[32,32,0]),int(a[32,32,0])+10)
        m.clearcoat_texture[:,:,0]=0;m.clearcoat_texture[:,:,1:]=1;c,_=s.render(bg)
        np.testing.assert_array_equal(a,c)
    def test_vulkan_guard(self):
        from vulkan_composite import batches
        s=PBRScene(64,64,40);s.add([[-1,-1,3],[1,-1,3],[0,1,3]],[[0,1,2]],Material(clearcoat_factor=.5))
        with self.assertRaisesRegex(ValueError,"clearcoat requires CPU"):batches(s,include_specular=True,include_maps=True)
