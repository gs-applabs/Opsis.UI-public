"""Exercise the actual PlateScene API; no GPU or external photo required."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import cv2 as cv
import numpy as np
from plate import PlateScene

class PlateMotionTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.a=np.random.default_rng(42).integers(0,256,(96,128,3),dtype=np.uint8)
        self.m=np.zeros((96,128),np.uint8);self.m[10:60,20:100]=255
        self.n=np.zeros_like(self.m);self.n[70:90,20:100]=255
        self.plate=self.asset('plate.png',self.a)
        self.mask=self.asset('mask.png',self.m);self.mask2=self.asset('mask2.png',self.n)
    def asset(self,name,a):
        p=self.root/name
        if not cv.imwrite(str(p),a):raise RuntimeError('fixture write failed')
        return dict(path=name,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),provenance='synthetic test fixture',license='test fixture')
    def layer(self,mask):
        return dict(mode='motion_fields',mask=mask,flow_top=[.05,.01],flow_bottom=[.02,-.01],cycles=2)
    def scene(self,layers,duration=30):
        p=self.root/'recipe.json';p.write_text(json.dumps(dict(plate=self.plate,layers=layers)))
        return PlateScene(p,128,96,duration)
    def test_motion_recipe_and_anchors(self):
        for d in (30,60):
            s=self.scene([self.layer(self.mask),self.layer(self.mask2)],d)
            a,b=s.frame(0),s.frame(3.75)
            np.testing.assert_array_equal(a,s.frame(d))
            np.testing.assert_array_equal(b[(self.m==0)&(self.n==0)],self.a[(self.m==0)&(self.n==0)])
            self.assertFalse(np.array_equal(a,b))
    def test_overlapping_masks_rejected(self):
        with self.assertRaisesRegex(ValueError,'overlap'):self.scene([self.layer(self.mask),self.layer(self.mask)])
    def test_order_rejected(self):
        with self.assertRaisesRegex(ValueError,'before other layers'):
            self.scene([{'mode':'rain','count':1},self.layer(self.mask)])
    def test_legacy_static(self):
        s=self.scene([]);np.testing.assert_array_equal(s.frame(10),self.a)
    def test_bad_asset_hash(self):
        m=dict(self.mask,sha256='0'*64)
        with self.assertRaisesRegex(ValueError,'hash mismatch'):self.scene([self.layer(m)])

if __name__=='__main__':unittest.main()
