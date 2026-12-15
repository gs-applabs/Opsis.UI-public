import unittest
import numpy as np
from water_optics import WaterOptics,dielectric,focusing

class Drive:
    def __init__(self):
        self.mask=np.zeros((48,64),np.float32);self.mask[3:-3,5:-5]=1
        self.y,self.x=np.mgrid[:48,:64].astype(np.float32)
    def fields(self,t,duration):
        p=t%duration/duration
        a=np.sin(self.x*.19+self.y*.13-2*np.pi*7*p)+.4*np.sin(self.x*.31-2*np.pi*8*p)
        return a,np.zeros_like(a)

class WaterOpticsTests(unittest.TestCase):
    def setUp(self):
        self.drive=Drive();self.image=np.full((48,64,3),100,np.uint8)
        self.bottom=np.broadcast_to(np.arange(64,dtype=np.uint8)[None,:,None]*3,self.image.shape).copy()
        self.reflection=np.flip(self.bottom,1).copy()
    def effect(self,**kw):return WaterOptics(self.drive,self.drive.mask,self.bottom,self.reflection,**kw)
    def test_fresnel(self):
        f,ct=dielectric(np.array([1.,.5,0.]),1.333)
        self.assertAlmostEqual(float(f[0]),((1-1.333)/(1+1.333))**2,places=7)
        self.assertLess(f[0],f[1]);self.assertEqual(f[-1],1.)
        np.testing.assert_allclose(dielectric([0,1],1)[0],0)
        self.assertTrue(np.all(ct>=0))
    def test_focusing(self):
        y,x=np.mgrid[:8,:12].astype(np.float32)
        np.testing.assert_allclose(focusing(x*0,y*0),1)
        self.assertGreater(focusing(-.2*x,-.2*y).min(),1)
        self.assertLess(focusing(.2*x,.2*y).max(),1)
    def test_full_period_and_mask(self):
        e=self.effect();a=e.apply(self.image,0,30)
        np.testing.assert_array_equal(a,e.apply(self.image,30,30))
        np.testing.assert_array_equal(a[self.drive.mask==0],self.image[self.drive.mask==0])
        self.assertFalse(np.array_equal(a,e.apply(self.image,15,30)))
    def test_absorption(self):
        a=self.effect(depth=0).fields(0,30)[-1];b=self.effect(depth=2).fields(0,30)[-1]
        np.testing.assert_allclose(a,1);self.assertTrue(np.all(b<a));self.assertTrue(np.all(b[...,2]<b[...,0]))
    def test_opacity(self):
        np.testing.assert_array_equal(self.effect(opacity=0).apply(self.image,0,30),self.image)
    def test_invalid(self):
        for kw in ({'ior':0},{'depth':-1},{'distortion':100},{'absorption':[0,0,-1]},{'caustics':2}):
            with self.assertRaises(ValueError):self.effect(**kw)
        with self.assertRaises(ValueError):WaterOptics(self.drive,np.ones_like(self.drive.mask),self.bottom,self.reflection)
        with self.assertRaises(ValueError):dielectric([-1])

if __name__=='__main__':unittest.main()
