import unittest
import numpy as np
from pbr_scene import Material,PBRScene
from vulkan_materials import batches
def fixture(mat):
    s=PBRScene(64,64,40,light=(0,0,-1))
    s.add([[-1,-1,3],[1,-1,3],[0,1,3]],[[0,1,2]],mat,[[0,0,0,1],[1,0,1,1],[.5,1,.5,0]])
    return s
class R34MaterialContract(unittest.TestCase):
    def test_six_maps_and_layout(self):
        b,_=batches(fixture(Material()))
        self.assertEqual(b[0][0].shape,(3,40));self.assertEqual(len(b[0][1]),6)
        self.assertEqual([x[2] for x in b[0][1]],["rgba8unorm-srgb","rgba8unorm","rgba8unorm","rgba8unorm","rgba8unorm-srgb","rgba8unorm"])
    def test_alpha_mask(self):
        m=Material(alpha_mode="MASK",opacity=.75,alpha_cutoff=.4,alpha_texture=np.full((2,2,1),.2))
        b,_=batches(fixture(m));np.testing.assert_allclose(b[0][0][:,-4:-2],[[.75,.4]]*3)
        np.testing.assert_array_equal(b[0][1][5][0][0][0,0],[51,51,51,255])
    def test_independent_uv(self):
        m=Material(mr_texture=np.ones((2,2,3)),texture_uv_sets={"mr_texture":1})
        b,_=batches(fixture(m));np.testing.assert_allclose(b[0][0][:,26:28],[[0,0],[1,0],[.5,1]])
    def test_emissive_and_mr_mips(self):
        q=np.array([[[0,0,0],[1,1,1]],[[1,1,1],[0,0,0]]],float);sp=(10497,10497,9729,9987)
        b,_=batches(fixture(Material(mr_texture=q,emissive_texture=q,samplers={"mr_texture":sp,"emissive_texture":sp})))
        self.assertEqual(int(b[0][1][1][0][-1][0,0,0]),128);self.assertEqual(int(b[0][1][4][0][-1][0,0,0]),188)
    def test_reject_blend(self):
        with self.assertRaises(ValueError):batches(fixture(Material(alpha_mode="BLEND")))
    def test_normal_scale(self):
        b,_=batches(fixture(Material(normal_texture=np.ones((2,2,3)),normal_scale=.7)));np.testing.assert_allclose(b[0][0][:,-2],.7)
    def test_integer_opacity_vertex_alpha(self):
        m=Material(alpha_mode="MASK",opacity=1,vertex_colors=np.array([[1.,1.,1.,.25]]*3))
        b,_=batches(fixture(m));np.testing.assert_allclose(b[0][0][:,-4],.25)
