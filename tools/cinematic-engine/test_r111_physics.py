import unittest
import numpy as np
from hydro_bed import advance_bed,bed_energy
from bore2d import advance
from fire_optics import integrate,project_fire_exact

class HydroTests(unittest.TestCase):
    def setUp(self):
        z,x=np.mgrid[:24,:32];self.bed=.15*(1+np.cos(x*2*np.pi/32)*np.cos(z*2*np.pi/24));self.q=np.zeros((24,32,3));self.q[...,0]=1-self.bed
    def test_lake_at_rest(self):
        q=self.q.copy()
        for _ in range(100):q=advance_bed(q,self.bed,.1,.1,.003)
        np.testing.assert_allclose(q,self.q,atol=1e-13)
    def test_flat_equivalence(self):
        q=self.q.copy();q[...,1]=.1
        np.testing.assert_allclose(advance_bed(q,np.zeros_like(self.bed),.1,.1,.003),advance(q,.1,.1,.003),atol=1e-15)
    def test_mass_energy(self):
        q=self.q.copy();q[8:16,8:24,0]+=.15;mass=q[...,0].sum();e=bed_energy(q,self.bed,.1,.1,9.81)
        for _ in range(100):q=advance_bed(q,self.bed,.1,.1,.003)
        self.assertAlmostEqual(q[...,0].sum(),mass,places=10);self.assertGreater(q[...,0].min(),0);self.assertLess(bed_energy(q,self.bed,.1,.1,9.81),e)
    def test_wet_dry_rejected(self):
        b=self.bed.copy();b[:,0]=10
        with self.assertRaisesRegex(ValueError,'wet/dry'):advance_bed(self.q,b,.1,.1,.003)
    def test_cfl(self):
        with self.assertRaisesRegex(ValueError,'CFL'):advance_bed(self.q,self.bed,.1,.1,1)

class FireTests(unittest.TestCase):
    def test_uniform_exact_and_resolution_independent(self):
        for n in (1,8,64):
            rho=np.ones((n,2,2))*.5;j=np.ones((*rho.shape,3))*2
            alpha,light=integrate(rho,j,4)
            np.testing.assert_allclose(alpha,1-np.exp(-2));np.testing.assert_allclose(light,1-np.exp(-2))
    def test_zero_extinction(self):
        rho=np.ones((8,2,2));j=np.ones((*rho.shape,3))*2
        a,e=integrate(rho,j,0);np.testing.assert_array_equal(a,0);np.testing.assert_allclose(e,2)
    def test_front_back_order(self):
        rho=np.array([[[2.]],[[0.]]]);j=np.zeros((2,1,1,3));j[1]=1
        self.assertAlmostEqual(integrate(rho,j,4)[1][0,0,0],.5*np.exp(-4))
        self.assertAlmostEqual(integrate(rho[::-1],j[::-1],4)[1][0,0,0],.5)
    def test_cold(self):
        a=np.zeros((2,8,2,2));a[0]=1;alpha,e=project_fire_exact(a);self.assertGreater(alpha.min(),0);np.testing.assert_array_equal(e,0)
    def test_invalid(self):
        rho=np.ones((2,2,2));j=np.ones((*rho.shape,3))
        for r,v,k in ((-rho,j,4),(rho,j,-1),(rho,j*np.nan,4)):
            with self.assertRaises(ValueError):integrate(r,v,k)
if __name__=='__main__':unittest.main()
