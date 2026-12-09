import unittest
import numpy as np
from pbr_scene import Material,PBRScene
from vulkan_textured import batches

def fixture(mat=None):
    s=PBRScene(64,64,40,light=(0,0,-1))
    s.add([[-1,-1,3],[1,-1,3],[0,1,3]],[[0,1,2]],mat or Material(unlit=True,base_texture=np.ones((4,4,3))),[[0,0],[1,0],[.5,1]])
    return s
class R33TextureContract(unittest.TestCase):
    def test_vertex_layout(self):
        b,_=batches(fixture());self.assertEqual(b[0][0].shape,(3,26));self.assertEqual(b[0][1][0].shape,(4,4,4))
    def test_mips(self):
        y,x=np.indices((8,8));tex=np.repeat(((x+y)%2)[...,None],3,axis=2)
        b,_=batches(fixture(Material(base_texture=tex,samplers={"base_texture":(10497,10497,9729,9987)})))
        self.assertEqual(len(b[0][1]),4);np.testing.assert_allclose(b[0][1][-1][0,0,:3],188,atol=1)
    def test_reject_unsupported(self):
        for mat in (Material(alpha_mode="BLEND"),Material(normal_texture=np.ones((2,2,3))),Material(mr_texture=np.ones((2,2,3)))):
            with self.assertRaises(ValueError):batches(fixture(mat))
    def test_uv_transform(self):
        mat=Material(base_texture=np.ones((2,2,3)),texture_transforms={"base_texture":{"offset":[.25,.25]}})
        b,_=batches(fixture(mat));np.testing.assert_allclose(b[0][0][:,13:15],[[.25,1.25],[1.25,1.25],[.75,.25]])
    def test_budget(self):
        s=fixture();s.environment=object()
        with self.assertRaisesRegex(ValueError,"IBL"):batches(s)
