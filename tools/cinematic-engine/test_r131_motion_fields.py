import unittest
import numpy as np
from motion_fields import MotionField
class Tests(unittest.TestCase):
    def setUp(self):
        self.a=np.random.default_rng(42).integers(0,256,(64,96,3),dtype=np.uint8)
        self.m=np.zeros((64,96),np.float32);self.m[10:54,10:86]=1
        self.f=np.zeros((64,96,2),np.float32);self.f[...,0]=16
    def obj(self):return MotionField(self.a,self.m,self.f,1800)
    def test_exact_endpoint(self):
        m=self.obj();np.testing.assert_array_equal(m.frame(0),m.frame(1800))
    def test_frozen_pixels(self):
        m=self.obj()
        for i in [1,450,900,1350,1799]:np.testing.assert_array_equal(m.frame(i)[self.m==0],self.a[self.m==0])
    def test_motion(self):
        m=self.obj();self.assertFalse(np.array_equal(m.frame(450),m.frame(0)))
    def test_zero_flow(self):
        self.f[:]=0;np.testing.assert_array_equal(self.obj().frame(450),self.a)
    def test_zero_mask(self):
        self.m[:]=0;np.testing.assert_array_equal(self.obj().frame(450),self.a)
    def test_copy(self):
        m=self.obj();before=m.frame(450);self.a[:]=0;self.m[:]=0;self.f[:]=0;np.testing.assert_array_equal(before,m.frame(450))
    def test_bad_values(self):
        self.f[0,0]=np.nan
        with self.assertRaises(ValueError):self.obj()
    def test_bad_index(self):
        m=self.obj()
        for i in [-1,1801,True]:
            with self.assertRaises(ValueError):m.frame(i)
if __name__=='__main__':unittest.main()
