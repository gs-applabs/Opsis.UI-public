"""Full-checkout PlateScene integration regression (requires existing engine dependencies)."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import cv2 as cv
import numpy as np
from plate import PlateScene
from reactive_fire import ReactiveFireLoop
from combustion import FireLoop


class PlateReactiveTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.plate=self.asset('plate.png',np.full((64,96,3),20,np.uint8))
        self.mask=self.asset('mask.png',np.full((64,96,3),255,np.uint8))
    def asset(self,name,frame):
        path=self.root/name
        self.assertTrue(cv.imwrite(str(path),frame))
        return {'path':name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'provenance':'synthetic fixture','license':'test-only'}
    def scene(self,model=None):
        layer={'mode':'combustion','mask':self.mask,'grid_shape':[8,8,8],'simulation_frames':16}
        if model is not None:layer['reaction_model']=model
        recipe=self.root/'recipe.json';recipe.write_text(json.dumps({'plate':self.plate,'layers':[layer]}))
        return PlateScene(recipe,96,64,30)
    def test_reactive(self):
        s=self.scene('reactive');self.assertIsInstance(s.layers[0]['effect'],ReactiveFireLoop)
        first=s.frame(0);middle=s.frame(15)
        self.assertEqual(first.shape,(64,96,3));self.assertEqual(first.dtype,np.uint8)
        np.testing.assert_array_equal(first,s.frame(30));self.assertFalse(np.array_equal(first,middle))
    def test_legacy_default(self):
        s=self.scene();self.assertIsInstance(s.layers[0]['effect'],FireLoop)
        np.testing.assert_array_equal(s.frame(0),self.scene('legacy').frame(0))
    def test_unknown_model(self):
        with self.assertRaisesRegex(ValueError,'unknown combustion reaction model'):self.scene('unknown')


if __name__=='__main__':unittest.main()
