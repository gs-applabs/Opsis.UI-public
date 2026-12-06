import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import cv2 as cv
import numpy as np
from aurora_meridian import AuroraMeridian,phase,FRAMES
from render_aurora_review import render,seam

class AuroraTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cv.setNumThreads(2);cls.scene=AuroraMeridian(640,360)
    def test_exact_endpoint(self):
        np.testing.assert_array_equal(self.scene.frame(0),self.scene.frame(FRAMES))
    def test_out_of_order(self):
        a=self.scene.frame(374);self.scene.frame(1700)
        np.testing.assert_array_equal(a,self.scene.frame(374))
    def test_raster(self):
        for i in (0,450,900,1350,1799):
            a=self.scene.frame(i);self.assertEqual(a.shape,(360,640,3));self.assertEqual(a.dtype,np.uint8)
    def test_motion_and_stable_shore(self):
        a,b=self.scene.frame(0),self.scene.frame(450)
        self.assertGreater(float(np.abs(a.astype(float)-b.astype(float)).mean()),.1)
        y=self.scene.shore;n=len(self.scene.shoreline)
        np.testing.assert_array_equal(a[y:y+n],b[y:y+n])
    def test_invalid_profiles_and_clock(self):
        for i in (-1,FRAMES+1,True,0.0):
            with self.assertRaises(ValueError):phase(i)
        with self.assertRaises(ValueError):AuroraMeridian(1920,1081)
    def test_seam(self):
        s=[np.full((2,2,3),v,np.uint8) for v in (1,2,3,2)]
        self.assertEqual(seam(s),{'startAdjacentMAE':1.,'endAdjacentMAE':1.,'seamMAE':1.,'seamRatio':1.})
    def test_refuse_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x-REVIEW.webm';p.write_bytes(b'keep')
            with self.assertRaises(FileExistsError):render(p,640,360)
            self.assertEqual(p.read_bytes(),b'keep')
    def test_memory_admission(self):
        with tempfile.TemporaryDirectory() as d,patch('render_aurora_review.available_ram',return_value=1):
            with self.assertRaisesRegex(RuntimeError,'RAM'):render(Path(d)/'x-REVIEW.webm',640,360)
    def test_bad_output(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):render(Path(d)/'approved.webm',640,360)

if __name__=='__main__':unittest.main()
