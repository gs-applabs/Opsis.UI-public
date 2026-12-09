import unittest
from unittest.mock import patch
import numpy as np
from bullet_backend import make_contact_clip,BulletClip,shape_spec

class R24Contracts(unittest.TestCase):
    def test_legacy_default(self):
        c=make_contact_clip(1,dict(positions=[[0,2,0]],velocities=[[0,0,0]],radii=[.2],masses=[1]))
        self.assertEqual(c.cache.shape[1],1)
    def test_unknown_backend(self):
        with self.assertRaises(ValueError):make_contact_clip(1,{"backend":"bogus"})
    def test_invalid_shape(self):
        for s in [{"type":"mesh"},{"type":"sphere","radius":-1},{"type":"box","rotation":[0,0,0,0]}]:
            with self.assertRaises(ValueError):shape_spec(s)
    def test_missing_optional_backend(self):
        import sys
        with patch.dict(sys.modules,{"pybullet":None}):
            with self.assertRaisesRegex(RuntimeError,"unavailable"):BulletClip(1,[{"shapes":[{"type":"box"}]}])
    def test_budget(self):
        with self.assertRaises(ValueError):BulletClip(1000,[{"shapes":[{"type":"box"}]}])
        with self.assertRaises(ValueError):BulletClip(1,[{"shapes":[{"type":"box"}]*17}])
