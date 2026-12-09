import unittest
import numpy as np
from motion_layer import MotionLayer
from motion_fields import MotionField

class MotionLayerTests(unittest.TestCase):
    def setUp(self):
        self.a=np.random.default_rng(42).integers(0,256,(96,128,3),dtype=np.uint8)
        self.m=np.zeros((96,128),np.float32);self.m[10:60,20:100]=1
    def obj(self,**kwargs):
        opts=dict(flow_top=[.05,.01],flow_bottom=[.02,-.01],cycles=2);opts.update(kwargs)
        return MotionLayer(self.a,self.m,**opts)
    def frame(self,layer,t,d=30):
        a=self.a.copy();layer.apply(a,t,d);return a
    def test_exact_30_and_60(self):
        layer=self.obj()
        for d in (30,60):np.testing.assert_array_equal(self.frame(layer,0,d),self.frame(layer,d,d))
    def test_anchors_and_motion(self):
        layer=self.obj();a=self.frame(layer,0);b=self.frame(layer,3.75)
        np.testing.assert_array_equal(b[self.m==0],self.a[self.m==0]);self.assertFalse(np.array_equal(a,b))
    def test_disjoint_layers_preserve_previous(self):
        layer=self.obj();a=self.frame(layer,3.75);self.m[:]=0;self.m[70:90,20:100]=1
        second=self.obj();before=a.copy();second.apply(a,3.75,30)
        np.testing.assert_array_equal(a[self.m==0],before[self.m==0])
    def test_roi_bounded(self):
        l,t,r,b=self.obj().roi;self.assertLess((r-l)*(b-t),96*128)
    def test_zero_flow(self):
        layer=self.obj(flow_top=[0,0],flow_bottom=[0,0]);np.testing.assert_array_equal(self.frame(layer,4),self.a)
    def test_invalid_motion(self):
        for opts in ({'cycles':0},{'cycles':True},{'flow_top':[.07,0]},{'flow_top':[float('nan'),0]}):
            with self.assertRaises(ValueError):self.obj(**opts)
    def test_invalid_mask(self):
        self.m[:]=0
        with self.assertRaises(ValueError):self.obj()
        self.m[0,0]=2
        with self.assertRaises(ValueError):self.obj()
    def test_invalid_time(self):
        layer=self.obj()
        with self.assertRaises(ValueError):self.frame(layer,0,0)
        with self.assertRaises(ValueError):self.frame(layer,float('nan'))
    def test_continuous_phase_preserves_discrete_api(self):
        flow=np.zeros((96,128,2),np.float32);flow[...,0]=5
        field=MotionField(self.a,self.m,flow,1800)
        for i in (0,1,333,1799,1800):np.testing.assert_array_equal(field.frame(i),field.sample(i/1800))
        with self.assertRaises(ValueError):field.sample(float('nan'))

if __name__=='__main__':unittest.main()
