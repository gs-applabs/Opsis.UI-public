import unittest
import numpy as np
from edge_denoise import EdgeDenoise

class DenoiseTests(unittest.TestCase):
    def setUp(self):
        self.a=np.random.default_rng(42).integers(0,256,(129,161,3),dtype=np.uint8)
    def test_tile_exact(self):
        self.assertTrue(np.array_equal(EdgeDenoise(tile=32).process(self.a),EdgeDenoise(tile=512).process(self.a)))
    def test_cache_exact(self):
        f=EdgeDenoise(tile=32);f.process(self.a);b=self.a.copy();b[31:35,31:35]=80
        self.assertTrue(np.array_equal(f.process(b),EdgeDenoise(tile=32,reuse=False).process(b)))
        self.assertGreater(f.stats['reusedTiles'],0);self.assertGreater(f.stats['processedTiles'],0)
    def test_flat(self):
        a=np.full((99,87,3),128,np.uint8);self.assertTrue(np.array_equal(a,EdgeDenoise().process(a)))
    def test_color_edge(self):
        a=np.empty((64,64,3),np.uint8);a[:,:32]=[255,0,0];a[:,32:]=[0,0,97]
        self.assertTrue(np.array_equal(a,EdgeDenoise(strength=1).process(a)))
    def test_noise(self):
        rng=np.random.default_rng(11);a=np.clip(128+rng.normal(0,5,(128,128,3)),0,255).astype(np.uint8)
        b=EdgeDenoise(strength=1).process(a)
        self.assertLess(np.mean((b.astype(float)-128)**2),np.mean((a.astype(float)-128)**2)*.75)
    def test_bypass(self):
        self.assertTrue(np.array_equal(self.a,EdgeDenoise(strength=0).process(self.a)))
    def test_no_overflow(self):
        a=np.full((64,64,3),255,np.uint8);self.assertTrue(np.array_equal(a,EdgeDenoise(strength=1).process(a)))
    def test_invalid(self):
        for value in (0,97,32.5,True):
            with self.assertRaises(ValueError):EdgeDenoise(threshold=value)
    def test_scene_cut(self):
        f=EdgeDenoise(tile=32);f.process(self.a);b=255-self.a
        self.assertTrue(np.array_equal(f.process(b),EdgeDenoise(tile=32,reuse=False).process(b)))
        self.assertEqual(f.stats['reusedTiles'],0)
    def test_cache_isolation(self):
        f=EdgeDenoise();b=f.process(self.a);expected=b.copy();b[:]=0
        self.assertTrue(np.array_equal(expected,f.process(self.a)))

if __name__=='__main__':unittest.main()
