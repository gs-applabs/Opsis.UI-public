import unittest
import numpy as np
from bore2d import Bore2D,advance

class BoreTests(unittest.TestCase):
    def field(self,**kw):
        return Bore2D(**dict(dict(width=8,length=8,duration=.8,cells_x=48,cells_z=48,frames=16),**kw))
    def test_constant(self):
        q=np.tile([1.,.2,-.1],(16,16,1));np.testing.assert_array_equal(advance(q,.1,.1,.004),q)
    def test_cfl(self):
        with self.assertRaisesRegex(ValueError,'CFL'):advance(np.tile([1.,0.,0.],(16,16,1)),.1,.1,1)
    def test_radial_conservation_and_symmetry(self):
        s=self.field();q=s.cache[-1];self.assertGreater(q[...,0].min(),0);self.assertLess(s.conservation_error,1e-9);self.assertLess(s.final_energy,s.initial_energy)
        np.testing.assert_allclose(q[...,0],q[...,0].T,atol=1e-12);self.assertGreater(np.abs(q[...,2]).max(),.01)
    def test_planar(self):
        s=self.field(initial='planar');q=s.cache[-1];np.testing.assert_allclose(q[...,2],0,atol=1e-12);np.testing.assert_allclose(q[...,0],np.broadcast_to(q[0,:,0],q[...,0].shape))
    def test_loop_foam(self):
        s=self.field();x,z=np.meshgrid(np.linspace(0,8,32),np.linspace(0,8,32));a,n,v=s.sample(x,z,.13);b,_,r=s.sample(x,z,.67)
        np.testing.assert_allclose(a,b,atol=1e-12);np.testing.assert_allclose(v,-r,atol=1e-12);np.testing.assert_allclose(np.linalg.norm(n,axis=-1),1);self.assertGreater(s.wake(x,z,.13)[1].max(),0);np.testing.assert_allclose(s.sample(x,z,0)[0],s.sample(x,z,.8)[0])
    def test_derivative(self):
        s=self.field();x,z,t=3.12,3.47,.13;e=1e-6;_,n,v=s.sample(x,z,t)
        for a,b,component in ((e,0,0),(0,e,2)):
            slope=(s.sample(x+a,z+b,t)[0]-s.sample(x-a,z-b,t)[0])/(2*e);self.assertAlmostEqual(slope,-n[component]/n[1],places=7)
        self.assertAlmostEqual(v,(s.sample(x,z,t+e)[0]-s.sample(x,z,t-e)[0])/(2*e),places=7)
    def test_budget(self):
        for kw in ({'cells_x':512},{'right_depth':0},{'frames':241},{'initial':'other'}):
            with self.assertRaises(ValueError):self.field(**kw)
    def test_forward_clamps(self):
        s=self.field(playback='forward');np.testing.assert_allclose(s.sample(4,4,.8)[0],s.sample(4,4,2)[0]);self.assertEqual(s.sample(4,4,2)[2],0)

if __name__=='__main__':unittest.main()
