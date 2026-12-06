import unittest
from types import SimpleNamespace
import numpy as np
from clearcoat import layer, unit
from vulkan_constant_coat import coat_factors, constant_channel


class ConstantCoat(unittest.TestCase):
    def material(self, **kw):
        return SimpleNamespace(**dict(dict(clearcoat_factor=.8, clearcoat_roughness=.6,
            clearcoat_texture=None, clearcoat_roughness_texture=None, clearcoat_normal_texture=None), **kw))

    def test_constant_channels(self):
        rng = np.random.default_rng(119)
        a, b = rng.random((7, 5, 3)), rng.random((3, 9, 3))
        a[..., 0] = .25; b[..., 1] = .5
        before = a.copy(), b.copy()
        self.assertEqual(coat_factors(self.material(clearcoat_texture=a, clearcoat_roughness_texture=b), True), (.2, .3))
        np.testing.assert_array_equal(a, before[0]); np.testing.assert_array_equal(b, before[1])

    def test_no_map(self):
        self.assertEqual(coat_factors(self.material(), True), (.8, .6))
        self.assertEqual(coat_factors(self.material(clearcoat_factor=0), False), (0, .6))

    def test_opt_in(self):
        for m in (self.material(), self.material(clearcoat_factor=0, clearcoat_texture=np.ones((1,1,3)))):
            with self.assertRaises(ValueError): coat_factors(m, False)
        with self.assertRaises(ValueError): coat_factors(self.material(), 1)

    def test_spatial_rejected(self):
        a = np.ones((2, 2, 3)); a[0, 0, 0] = .999999
        with self.assertRaisesRegex(ValueError, 'spatial'): coat_factors(self.material(clearcoat_texture=a), True)
        a[0, 0, 1] = .9
        with self.assertRaisesRegex(ValueError, 'spatial'): coat_factors(self.material(clearcoat_roughness_texture=a), True)

    def test_normal_map_rejected(self):
        with self.assertRaisesRegex(ValueError, 'normal'): coat_factors(self.material(clearcoat_normal_texture=np.array([[[.5,.5,1.]]])), True)

    def test_invalid_texture(self):
        for a in (np.zeros((2,2)), np.zeros((0,2,3)), np.zeros((4097,1,3)), np.full((1,1,3), np.nan), np.full((1,1,3), -1), np.full((1,1,3), 2), np.ones((1,1,3),dtype=complex)):
            with self.subTest(shape=a.shape), self.assertRaises(ValueError): constant_channel(a, 0)

    def test_invalid_scalar(self):
        for factor in (True, -1, 2, float('nan')):
            with self.assertRaises(ValueError): coat_factors(self.material(clearcoat_factor=factor), True)

    def test_radiance_equivalence(self):
        rng=np.random.default_rng(119); n=unit(rng.normal(size=(4096,3))); v=unit(rng.normal(size=(4096,3))); l=unit(rng.normal(size=(4096,3)))
        base=rng.random((4096,3)); refl=rng.random((4096,3)); vis=rng.random(4096)
        a=np.full((2,3,3), .25); b=np.full((3,2,3), .5)
        f,r=coat_factors(self.material(clearcoat_texture=a,clearcoat_roughness_texture=b),True)
        expected=layer(base,n,v,l,np.full(4096,.8)*.25,np.full(4096,.6)*.5,vis,reflection=refl)
        actual=layer(base,n,v,l,f,r,vis,reflection=refl)
        np.testing.assert_allclose(actual,expected,rtol=0,atol=2e-15)

if __name__ == '__main__': unittest.main()
