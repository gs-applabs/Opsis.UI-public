import unittest
import numpy as np
from fragment_composite import buffer_budget,resolve_fragments
from pbr_scene import Material,PBRScene
from vulkan_composite import batches

def crossing():
    s=PBRScene(64,64,40,shadow_size=64)
    for sign,color in ((1,(1,0,0)),(-1,(0,0,1))):
        s.add([[-1,-1,3-sign],[1,-1,3+sign],[1,1,3+sign],[-1,1,3-sign]],[[0,1,2],[0,2,3]],Material(unlit=True,base_color=color,alpha_mode="BLEND",opacity=.5))
    return s
class R37Fragments(unittest.TestCase):
    def fixture(self):
        bg=np.zeros((1,2,3),np.uint8);z=np.full((1,2),np.inf);c=np.array([[2,2]],np.uint32);r=np.zeros((1,2,2,8),np.float32)
        r[:,:,0,:5]=[1,0,0,.5,2];r[:,:,1,:5]=[0,0,1,.5,4];r[0,1,:,4]=[4,2]
        return bg,z,c,r
    def test_depth_order(self):
        b,z,c,r=self.fixture();out=resolve_fragments(b,z,c,r)
        np.testing.assert_allclose(out[0],[[137,0,188],[188,0,137]],atol=1)
        np.testing.assert_array_equal(out,resolve_fragments(b,z,c,r[:,:,::-1]))
    def test_opaque_occlusion(self):
        b,z,c,r=self.fixture();z[:]=3
        np.testing.assert_allclose(resolve_fragments(b,z,c,r)[0],[[0,0,188],[188,0,0]],atol=1)
    def test_overflow(self):
        b,z,c,r=self.fixture();c[0,0]=3
        with self.assertRaisesRegex(RuntimeError,"capacity"):resolve_fragments(b,z,c,r)
    def test_coincident(self):
        b,z,c,r=self.fixture();r[0,0,:,4]=2
        with self.assertRaisesRegex(RuntimeError,"coincident"):resolve_fragments(b,z,c,r)
    def test_budget(self):
        self.assertEqual(buffer_budget(64,64,8),64*64*260)
        with self.assertRaises(ValueError):buffer_budget(3840,2160,8)
    def test_crossing_explicit_opt_in(self):
        with self.assertRaises(ValueError):batches(crossing())
        b,_=batches(crossing(),per_pixel=True);self.assertEqual(len(b),2)
