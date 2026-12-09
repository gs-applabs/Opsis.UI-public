import unittest
import numpy as np
from clearcoat import validate,coat_weight,layer
class R43ClearcoatMath(unittest.TestCase):
    def test_validation(self):
        for f,r in [(-1,0),(1,2),(True,0),(0,float("nan"))]:
            with self.assertRaises(ValueError):validate(f,r)
        validate(1,0)
    def test_endpoints(self):
        n=np.array([[0,0,-1.],[0,0,-1.]])
        v=np.array([[0,0,-1.],[1,0,0.]])
        np.testing.assert_allclose(coat_weight(n,v,[1,.5]),[.04,.5])
    def test_disabled_exact(self):
        n=np.array([[0,0,-1.]])
        b=np.array([[.2,.7,1.]])
        np.testing.assert_array_equal(layer(b,n,n,n,0,0),b)
    def test_emission_attenuation(self):
        n=np.array([[0,0,-1.]])
        b=np.array([[2.,1.,.5]])
        np.testing.assert_allclose(layer(b,n,n,-n,1,.5),b*.96)
    def test_roughness_and_independent_normal(self):
        n=np.array([[0,0,-1.]])
        b=np.zeros((1,3))
        self.assertGreater(layer(b,n,n,n,1,.3)[0,0],layer(b,n,n,n,1,.8)[0,0])
        np.testing.assert_allclose(layer(b,-n,n,n,1,.3),0)
    def test_environment_layer(self):
        n=np.array([[0,0,-1.]])
        b=np.ones((1,3));ref=np.array([[2.,0,0]])
        np.testing.assert_allclose(layer(b,n,n,-n,1,.5,reflection=ref),[[1.04,.96,.96]])
