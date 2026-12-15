import unittest
import numpy as np
from water_obstacles import ObstacleWake

class Drive:
    def __init__(self):
        y,x=np.mgrid[:80,:120].astype(np.float32)
        self.mask=np.ones_like(x);self.mask[:5]=0;self.mask[-5:]=0
        self.mask[(x-40)**2+(y-40)**2<64]=0
        self.along=x/119;self.cross=(y-40)/119;self.cycles=7

class WakeTests(unittest.TestCase):
    def setUp(self):
        self.drive=Drive();self.image=np.full((80,120,3),90,np.uint8)
        self.obstacles=[{'center':[40/119,40/79],'radius':.06}]
    def effect(self,**kw):return ObstacleWake(self.drive,self.drive.mask,self.obstacles,**kw)
    def test_downstream(self):
        e=self.effect();a,b=e.fields(.2,30)
        np.testing.assert_array_equal(a[:,:40],0);np.testing.assert_array_equal(b[:,:40],0)
        self.assertGreater(np.abs(a[:,50:]).max(),0)
    def test_loop_and_anchors(self):
        e=self.effect();a=e.apply(self.image,0,30)
        np.testing.assert_array_equal(a,e.apply(self.image,30,30))
        np.testing.assert_array_equal(a[self.drive.mask==0],self.image[self.drive.mask==0])
        self.assertFalse(np.array_equal(a,e.apply(self.image,15,30)))
    def test_multiple(self):
        o=self.obstacles+[{'center':[40/119,40/79],'radius':.04}]
        e=ObstacleWake(self.drive,self.drive.mask,o)
        a,b=e.fields(.1,30);self.assertLessEqual(np.abs(a).max(),1);self.assertLessEqual(b.max(),.5)
    def test_zero_opacity(self):
        np.testing.assert_array_equal(self.effect(opacity=0).apply(self.image,1,30),self.image)
    def test_invalid(self):
        for o in ([],[{'center':[.9,.5],'radius':.04}], [{'center':[.3,.5],'radius':1}],self.obstacles*9):
            with self.assertRaises(ValueError):ObstacleWake(self.drive,self.drive.mask,o)
        with self.assertRaises(ValueError):ObstacleWake(self.drive,np.ones_like(self.drive.mask),self.obstacles)
        with self.assertRaises(ValueError):self.effect(cycles=0)

if __name__=='__main__':unittest.main()
