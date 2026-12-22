import unittest
import numpy as np
from bore2d import Bore2D

class HLLIntegration(unittest.TestCase):
    def test_existing_bore_optional_hll(self):
        kw=dict(width=8.,length=8.,duration=.8,cells_x=48,cells_z=48,frames=16,
                bed_height=.7,shoreline=True,initial='planar',playback='forward')
        base=Bore2D(**kw);explicit=Bore2D(**kw,shoreline_flux='rusanov')
        np.testing.assert_array_equal(base.cache,explicit.cache)
        h=Bore2D(**kw,shoreline_flux='hll')
        self.assertEqual(h.report()['shorelineFlux'],'hll')
        self.assertIn('HLL',h.report()['solver'])
        self.assertGreaterEqual(h.cache[...,0].min(),0.)
        self.assertLess(h.conservation_error,1e-9)
        self.assertLessEqual(h.final_energy,h.initial_energy)
        self.assertFalse(h.report()['overturning'])
        self.assertFalse(np.array_equal(base.cache[-1],h.cache[-1]))
        v,f,n=h.mesh(.4,32,32)
        self.assertGreater(len(f),0);self.assertTrue(np.isfinite(v).all());self.assertTrue(np.isfinite(n).all())
    def test_hll_requires_shoreline(self):
        with self.assertRaises(ValueError):Bore2D(shoreline_flux='hll')

if __name__=='__main__':unittest.main()
