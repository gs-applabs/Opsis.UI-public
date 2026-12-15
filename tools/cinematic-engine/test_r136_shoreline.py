import unittest
import numpy as np
from shoreline import advance_shoreline, wet_speeds, wet_energy

class ShorelineTests(unittest.TestCase):
    def test_partially_dry_lake_at_rest(self):
        z,x=np.mgrid[:24,:32];bed=.55*(1+np.cos(x*2*np.pi/32));q=np.zeros((24,32,3));q[...,0]=np.maximum(.7-bed,0)
        ref=q.copy()
        for _ in range(100):q=advance_shoreline(q,bed,.1,.1,.003)
        np.testing.assert_allclose(q,ref,atol=2e-13)
    def test_dry_flat_bed_dam_break(self):
        q=np.zeros((24,48,3));q[:,:24,0]=1;bed=np.zeros(q.shape[:2]);mass=q[...,0].sum();energy=wet_energy(q,bed,.1,.1,9.81)
        for _ in range(80):
            sx,sz=wet_speeds(q,9.81);q=advance_shoreline(q,bed,.1,.1,.3/(sx.max()/.1+sz.max()/.1))
        self.assertGreater(q[:,24,0].min(),.01)
        self.assertGreaterEqual(q[...,0].min(),0)
        self.assertAlmostEqual(q[...,0].sum(),mass,places=9)
        self.assertLess(wet_energy(q,bed,.1,.1,9.81),energy)
    def test_dry_state(self):
        q=np.zeros((16,16,3));bed=np.zeros(q.shape[:2]);np.testing.assert_array_equal(advance_shoreline(q,bed,.1,.1,.01),q)
    def test_bad_state(self):
        q=np.zeros((16,16,3));bed=np.zeros(q.shape[:2]);q[0,0,1]=1
        with self.assertRaises(ValueError):advance_shoreline(q,bed,.1,.1,.01)
    def test_cfl(self):
        q=np.zeros((16,16,3));q[...,0]=1
        with self.assertRaisesRegex(ValueError,'CFL'):advance_shoreline(q,np.zeros(q.shape[:2]),.1,.1,1)

if __name__=='__main__':unittest.main()
