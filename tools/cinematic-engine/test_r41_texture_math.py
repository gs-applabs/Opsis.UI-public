import unittest
import numpy as np
from specular_factors import textured_payload,mixed_endpoints,schlick

class R41TextureMath(unittest.TestCase):
    def test_channels(self):
        q=textured_payload(1.5,.5,[2,1,1],[0,.5,1],[[1,1,1],[1,.5,0],[.5,1,1]])
        np.testing.assert_allclose(q,[[0,0,0,0],[.02,.005,0,.25],[.02,.02,.02,.5]])
    def test_grazing(self):
        q=textured_payload(1.5,1,[1,1,1],[.2,.8],np.ones((2,3)))
        np.testing.assert_allclose(schlick(q[:,:3],q[:,3:4],[0,0]),[[.2]*3,[.8]*3])
    def test_clamp_before_weight(self):
        np.testing.assert_allclose(textured_payload(1.5,.5,[100,1,0],[.5],[[1,1,1]]),[[.25,.01,0,.25]])
    def test_metal(self):
        q=textured_payload(1.5,0,[1,1,1],[0,1],np.ones((2,3)))
        b=np.array([[.2,.3,.4],[.7,.1,.2]])
        f0,f90=mixed_endpoints(b,np.ones(2),sampled=q)
        np.testing.assert_array_equal(f0,b);np.testing.assert_array_equal(f90,1)
    def test_mixed_metal(self):
        q=textured_payload(1.5,1,[1,1,1],[.5],[[1,0,0]])
        f0,f90=mixed_endpoints(np.array([[.4,.2,.1]]),np.array([.5]),sampled=q)
        np.testing.assert_allclose(f0,[[.21,.1,.05]]);np.testing.assert_allclose(f90,[[.75]])
    def test_invalid(self):
        for s,c in [([1.1],[[1,1,1]]),([.5],[[1,1,-1]]),([.5],[[1,1]]),([float("nan")],[[1,1,1]])]:
            with self.assertRaises(ValueError):textured_payload(1.5,1,[1,1,1],s,c)
        with self.assertRaises(ValueError):mixed_endpoints(np.ones((1,3)),np.zeros(1),sampled=[[1,0,0,.5]])
