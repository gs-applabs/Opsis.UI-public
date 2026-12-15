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

class ShorelineIntegrationTests(unittest.TestCase):
    def test_existing_bore_mesh(self):
        from bore2d import Bore2D
        b=Bore2D(width=8.,length=8.,duration=.8,cells_x=48,cells_z=48,frames=16,
                 bed_height=.7,shoreline=True,initial='planar',playback='forward')
        self.assertEqual(b.cache[0,...,0].min(),0.)
        self.assertLess(b.conservation_error,1e-9)
        self.assertLessEqual(b.final_energy,b.initial_energy)
        x,z=np.meshgrid(np.linspace(0,8,32),np.linspace(0,8,32))
        _,foam=b.wake(x,z,.13)
        self.assertTrue(np.isfinite(foam).all())
        v,f,n=b.mesh(0.,32,32)
        self.assertGreater(len(f),0)
        self.assertLess(len(f),2*31*31)
        q,_=b._state(0.)
        depth=b._interp(q[...,0],b._coords(v[:,0],v[:,2]))
        self.assertTrue(np.all(depth[f]>1e-6))
        self.assertTrue(np.isfinite(n).all())
        self.assertTrue(b.report()['shoreline'])
        self.assertFalse(b.report()['overturning'])

if __name__=='__main__':unittest.main()
