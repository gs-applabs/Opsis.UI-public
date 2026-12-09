import unittest
import numpy as np
from vulkan_specular_payload import material_uniform,pack_uv
from specular_factors import textured_payload
class R42Payload(unittest.TestCase):
    def test_default(self):
        np.testing.assert_allclose(material_uniform(1.5,1,[1,1,1],False),[.04,.04,.04,1,0,0,0,0])
    def test_clamp_after_texture(self):
        q=material_uniform(1.5,.5,[100,1,0],True)
        np.testing.assert_allclose(q[:5],[4,.04,0,.5,1])
        c=np.array([[.1,.5,1]]);strength=np.array([.5])
        expected=textured_payload(1.5,.5,[100,1,0],strength,c)
        w=q[3]*strength[:,None];np.testing.assert_allclose(np.column_stack([np.minimum(q[:3]*c,1)*w,w]),expected,rtol=1e-6)
    def test_custom_flag(self):
        self.assertEqual(material_uniform(1.5,1,[1,1,1],True)[4],1)
        self.assertEqual(material_uniform(1.5,.2,[1,1,1],False)[4],1)
    def test_uv_layout(self):
        a=np.array([[.2,.3],[.4,.5]]);b=np.array([[.6,.7],[.8,.9]])
        q=pack_uv(a,b);self.assertEqual(q.dtype,np.float32);self.assertTrue(q.flags.c_contiguous);np.testing.assert_allclose(q,np.column_stack([a,b]))
    def test_validation(self):
        with self.assertRaises(ValueError):material_uniform(1.5,1,[1e100,1,1],True)
        for a,b in [([[0,0]],[[1,1],[2,2]]),([[float("nan"),0]],[[0,0]])]:
            with self.assertRaises(ValueError):pack_uv(a,b)
