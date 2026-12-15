import unittest
import numpy as np
from water_flow import WaterFlow,PROFILES,path_fields,travel_coordinate,wheel_motion

class WaterFlowTests(unittest.TestCase):
    def setUp(self):
        self.mask=np.zeros((48,64),np.float32);self.mask[8:40,12:52]=1
        self.image=np.full((48,64,3),100,np.uint8)
    def test_profiles_loop_and_anchors(self):
        for profile in PROFILES:
            with self.subTest(profile=profile):
                effect=WaterFlow(self.mask,[[.5,.1],[.5,.9]],profile)
                a=effect.apply(self.image,0,30);b=effect.apply(self.image,30,30)
                np.testing.assert_array_equal(a,b)
                np.testing.assert_array_equal(a[self.mask==0],self.image[self.mask==0])
                self.assertFalse(np.array_equal(a,effect.apply(self.image,15,30)))
    def test_path_orientation(self):
        a,c=path_fields(64,48,[[0,.5],[1,.5]])
        self.assertGreater(a[24,-1],a[24,0])
        self.assertGreater(c[-1,32],c[0,32])
        a,_=path_fields(64,48,[[1,.5],[0,.5]])
        self.assertGreater(a[24,0],a[24,-1])
    def test_gravity_proxy(self):
        s=np.linspace(0,1,100);q=travel_coordinate(s,5)
        self.assertTrue(np.all(np.diff(q)>0))
        self.assertGreater(q[1]-q[0],q[-1]-q[-2])
        np.testing.assert_allclose(travel_coordinate(s,0),s)
    def test_impact_mask(self):
        effect=WaterFlow(self.mask,[[0,.5],[1,.5]],'river',impact_mask=np.zeros_like(self.mask))
        self.assertEqual(effect.fields(.4,30)[1].max(),0)
        with self.assertRaises(ValueError):WaterFlow(self.mask,[[0,.5],[1,.5]],impact_mask=np.ones_like(self.mask))
    def test_invalid(self):
        for path in ([[0,0],[0,0]],[[0,0],[2,1]],[[.5,.9],[.5,.1]]):
            with self.assertRaises(ValueError):WaterFlow(self.mask,path,'waterfall')
        with self.assertRaises(ValueError):WaterFlow(self.mask,[[0,0],[1,1]],cycles=1.5)
    def test_wheel(self):
        self.assertEqual(wheel_motion(-6,[0,0,1])['revolutions'],-6)
        for rev in (0,1.5,True,121):
            with self.assertRaises(ValueError):wheel_motion(rev,[0,0,1])

if __name__=='__main__':unittest.main()
