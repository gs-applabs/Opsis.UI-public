import unittest
import numpy as np
from adaptive_detail import AdaptiveDetail

class DetailTests(unittest.TestCase):
    def setUp(self):
        self.a=np.random.default_rng(42).integers(0,256,(129,161,3),dtype=np.uint8)
    def test_tiling_exact(self):
        self.assertTrue(np.array_equal(AdaptiveDetail(tile=32).process(self.a),AdaptiveDetail(tile=512).process(self.a)))
    def test_reuse_exact(self):
        a=AdaptiveDetail(tile=32);a.process(self.a);b=self.a.copy();b[31:34,31:34]=80
        actual=a.process(b);expected=AdaptiveDetail(tile=32,reuse=False).process(b)
        self.assertTrue(np.array_equal(actual,expected));self.assertGreater(a.stats['reusedTiles'],0);self.assertGreater(a.stats['processedTiles'],0)
    def test_unchanged(self):
        a=AdaptiveDetail(tile=32);x=a.process(self.a);y=a.process(self.a)
        self.assertTrue(np.array_equal(x,y));self.assertEqual(a.stats['processedTiles'],0)
    def test_flat(self):
        a=np.full((99,87,3),128,np.uint8);self.assertTrue(np.array_equal(a,AdaptiveDetail().process(a)))
    def test_no_channel_shift(self):
        a=AdaptiveDetail().process(self.a).astype(int)-self.a.astype(int)
        self.assertTrue(np.array_equal(a[...,0],a[...,1]));self.assertTrue(np.array_equal(a[...,1],a[...,2]))
    def test_zero(self):
        self.assertTrue(np.array_equal(self.a,AdaptiveDetail(strength=0).process(self.a)))
    def test_cache_isolation(self):
        a=AdaptiveDetail();x=a.process(self.a);expected=x.copy();x[:]=0
        self.assertTrue(np.array_equal(expected,a.process(self.a)))
    def test_shape_change(self):
        a=AdaptiveDetail();a.process(self.a);a.process(self.a[:20,:20]);self.assertEqual(a.stats['reusedTiles'],0)
    def test_invalid(self):
        for s in (-1,2,float('nan')):
            with self.assertRaises(ValueError):AdaptiveDetail(strength=s)
        with self.assertRaises(ValueError):AdaptiveDetail().process(self.a.astype(float))

if __name__=='__main__':unittest.main()
