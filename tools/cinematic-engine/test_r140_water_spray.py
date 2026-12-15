import unittest
import numpy as np
from water_spray import WaterSpray, ImpactRipples, PROFILES

class WaterImpactTests(unittest.TestCase):
    def setUp(self):
        self.mask=np.zeros((80,100),np.float32);self.mask[8:70,15:85]=1
        self.image=np.full((80,100,3),90,np.uint8)
    def test_profiles_loop_and_anchors(self):
        for name in PROFILES:
            s=WaterSpray(self.mask,[.5,.7],profile=name,duration=4.,count=384,metres_per_height=1.)
            a=s.apply(self.image,0,4.);b=s.apply(self.image,4.,4.)
            np.testing.assert_array_equal(a,b)
            np.testing.assert_array_equal(a[self.mask==0],self.image[self.mask==0])
            self.assertFalse(np.array_equal(a,s.apply(self.image,2.,4.)))
            self.assertGreater(s.alpha(0).max(),0)
    def test_ballistic_acceleration(self):
        s=WaterSpray(self.mask,[.5,.7],duration=4.,count=1)
        t=s.birth[0]+s.life[0]*.2;dt=s.life[0]*.1
        i,p,v,_=s.particles(t);j,q,u,_=s.particles(t+dt)
        np.testing.assert_array_equal(i,j)
        np.testing.assert_allclose(u[:,1]-v[:,1],9.81*s.scale*dt,rtol=1e-10)
        self.assertLess(p[0,1],s.origin[1]);self.assertLess(q[0,1],p[0,1])
    def test_ripples_loop_and_mask(self):
        r=ImpactRipples(self.mask,[.5,.5]);a=r.apply(self.image,0,30.)
        np.testing.assert_array_equal(a,r.apply(self.image,30.,30.))
        np.testing.assert_array_equal(a[self.mask==0],self.image[self.mask==0])
        self.assertFalse(np.array_equal(a,r.apply(self.image,15.,30.)))
    def test_zero_opacity(self):
        s=WaterSpray(self.mask,[.5,.7],opacity=0)
        np.testing.assert_array_equal(s.apply(self.image,0,30.),self.image)
        r=ImpactRipples(self.mask,[.5,.5],opacity=0)
        np.testing.assert_array_equal(r.apply(self.image,0,30.),self.image)
    def test_determinism(self):
        a=WaterSpray(self.mask,[.5,.7],seed=4,duration=4.)
        b=WaterSpray(self.mask,[.5,.7],seed=4,duration=4.)
        np.testing.assert_array_equal(a.alpha(.41),b.alpha(.41))
    def test_invalid(self):
        for kw in ({'count':769},{'duration':0},{'metres_per_height':0},{'seed':-1},{'mist':1.1},{'profile':'other'}):
            with self.assertRaises(ValueError):WaterSpray(self.mask,[.5,.7],**kw)
        with self.assertRaises(ValueError):ImpactRipples(self.mask,[2,.5])
        with self.assertRaises(ValueError):ImpactRipples(self.mask,[.5,.5],aspect=0)
        with self.assertRaises(ValueError):WaterSpray(self.mask,[.5,.7]).alpha(float('nan'))

if __name__=='__main__':unittest.main()
