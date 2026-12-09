import unittest
import numpy as np
from reactive_fire import reaction,oxidize_intermediate,transport,ReactiveFire,ReactiveFireLoop

class ReactionTests(unittest.TestCase):
    def test_mass(self):
        f,o,p,h=reaction(np.array([2.,1.]),np.array([1.,2.]),np.ones(2),.1)
        np.testing.assert_allclose(f+o+p,[3,3]);self.assertTrue(np.all(h>1))
    def test_oxygen_limited(self):
        f,o,p,h=reaction(np.ones(3),np.zeros(3),np.ones(3),.1)
        np.testing.assert_array_equal(f,np.ones(3));np.testing.assert_array_equal(p,np.zeros(3))
    def test_cold(self):
        f,o,p,h=reaction(np.ones(3),np.ones(3),np.zeros(3),.1)
        self.assertFalse(p.any())
    def test_invalid(self):
        with self.assertRaises(ValueError):reaction([1],[-1],[1],.1)
    def test_second_reaction_mass(self):
        i,o,p,h=oxidize_intermediate(np.ones(3),np.ones(3),np.ones(3),.1)
        np.testing.assert_allclose(i+o+p,2);self.assertTrue(np.all(p>0));self.assertTrue(np.all(h>1))
    def test_second_reaction_blocked(self):
        i,o,p,h=oxidize_intermediate(np.ones(3),np.zeros(3),np.ones(3),.1)
        self.assertFalse(p.any());np.testing.assert_array_equal(i,np.ones(3))
    def test_transport_mass(self):
        q=np.random.default_rng(42).random((8,8,8));u=np.random.default_rng(12).uniform(-1,1,(3,*q.shape));a=transport(q,u,.1)
        self.assertAlmostEqual(q.sum(),a.sum(),places=10);self.assertGreaterEqual(a.min(),0)
    def test_transport_wrap(self):
        q=np.zeros((8,8,8));q[-1,0,0]=1;u=np.zeros((3,*q.shape));u[0]=1;a=transport(q,u,.1)
        self.assertAlmostEqual(a[0,0,0],.1);self.assertAlmostEqual(a[-1,0,0],.9)
    def test_cfl(self):
        with self.assertRaisesRegex(ValueError,'CFL'):transport(np.ones((8,8,8)),np.ones((3,8,8,8))*10,.1)
    def test_coupled_steps(self):
        s=ReactiveFire((8,8,8));src=np.zeros(s.shape);src[3:5,5:7,3:5]=1
        for _ in range(80):a=s.step(src,src*2)
        self.assertGreater(s.intermediate.sum(),0);self.assertGreater(s.products.sum(),0);self.assertLess(s.oxygen.sum(),s.initial_mass);self.assertGreater(np.linalg.norm(s.u),0)
        self.assertLess(s.max_mass_error,1e-8);self.assertTrue(np.isfinite(a).all());self.assertGreaterEqual(a.min(),0)
    def test_projection(self):
        s=ReactiveFire((8,8,8));u=s.project(np.random.default_rng(3).normal(size=(3,*s.shape)));m=np.fft.fftn(u,axes=(1,2,3))
        self.assertLess(np.max(np.abs(sum(k*v for k,v in zip(s.k,m)))),1e-10)
    def test_bad_source_no_mutation(self):
        s=ReactiveFire((8,8,8));q=np.zeros(s.shape)
        with self.assertRaises(ValueError):s.step(q,q-1)
        self.assertEqual(s.injected,0);self.assertFalse(s.fuel.any())
    def test_loop(self):
        f=ReactiveFireLoop((8,8,8),16,1)
        np.testing.assert_array_equal(f.sample(0,30),f.sample(30,30));self.assertFalse(np.array_equal(f.sample(0,30),f.sample(15,30)))
    def test_budget(self):
        with self.assertRaises(ValueError):ReactiveFireLoop((128,128,128),120)

if __name__=='__main__':unittest.main()
