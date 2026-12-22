import math
import unittest
import numpy as np
from alpine_gust import CAMERA,gust_layers
from motion_layer import MotionLayer


class AlpineGustTests(unittest.TestCase):
    def fixture(self):
        y,x=np.mgrid[:180,:320]
        rgb=np.empty((180,320,3),np.uint8)
        rgb[:,:,0]=30+(x*7+y*13)%70
        rgb[:,:,1]=np.where(y>108,150+(x+y)%90,70)
        rgb[:,:,2]=35+(x*11+y*3)%70
        return rgb
    def test_camera_and_disjoint_foreground(self):
        self.assertEqual(CAMERA,(105.,2.,70.))
        layers=gust_layers(self.fixture())
        masks=[m>0 for _,m,_ in layers]
        self.assertEqual(int(np.sum(masks,axis=0).max()),1)
        self.assertFalse(any(m[:108].any() for m in masks))
        cycles=[v['cycles'] for _,_,v in layers]
        self.assertEqual(cycles,[3,4,5]);self.assertEqual(math.gcd(*cycles),1)
        self.assertTrue(all(v['second_half_scale']!=1 for _,_,v in layers))
    def test_actual_motion_anchors_and_endpoint(self):
        rgb=self.fixture();base=rgb[:,:,::-1].copy()
        specs=gust_layers(rgb);active=np.logical_or.reduce([m>0 for _,m,_ in specs])
        layers=[MotionLayer(base,m.astype(np.float32)/255,**{k:v for k,v in spec.items() if k!='mode'}) for _,m,spec in specs]
        def frame(t):
            f=base.copy()
            for l in layers:l.apply(f,t,30)
            return f
        np.testing.assert_array_equal(frame(0),frame(30))
        f=frame(4.1)
        np.testing.assert_array_equal(f[~active],base[~active])
        self.assertTrue(np.any(f[active]!=base[active]))
    def test_insufficient_foreground_rejected(self):
        with self.assertRaisesRegex(ValueError,'coverage'):gust_layers(np.zeros((180,320,3),np.uint8))


if __name__=='__main__':unittest.main()
