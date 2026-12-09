import unittest,tempfile,json
from pathlib import Path
import numpy as np
from vdb_projection import project
from fluid_video import render_fluid
from test_r27_fluid import fixture

class R30VDBProjection(unittest.TestCase):
    def test_deterministic_empty(self):
        d=np.zeros((8,8,8));a=project(d);np.testing.assert_array_equal(a,project(d))
        self.assertEqual(len(np.unique(a.reshape(-1,3),axis=0)),1)
    def test_real_flame_drives_emission(self):
        d=np.zeros((8,8,8));f=d.copy();f[2:5,2:5,1:4]=1
        a=project(d,f);b=project(d)
        self.assertGreater(a[:,:,0].max(),b[:,:,0].max())
        self.assertFalse(np.array_equal(a,b))
    def test_density_attenuates_flame(self):
        d=np.zeros((8,8,8));f=d.copy();f[2:5,5:7,2:5]=2
        a=project(d,f);d[:,0:4,:]=5;b=project(d,f)
        self.assertLess(b[4,3,0],a[4,3,0])
    def test_smoke_without_flame(self):
        d=np.zeros((8,8,8));d[2:5,2:5,2:5]=1
        self.assertFalse(np.array_equal(project(d),project(np.zeros_like(d))))
    def test_invalid(self):
        for d in (np.zeros((2,2)),np.full((2,2,2),np.nan),np.full((2,2,2),-1),np.zeros((81,1,1))):
            with self.assertRaises(ValueError):project(d)
    def test_explicit_interpreter(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);spec=p/"input.json";spec.write_text(json.dumps(fixture("fire")))
            with self.assertRaisesRegex(ValueError,"explicit OpenVDB"):render_fluid(spec,p/"out.webm",gas_backend="openvdb-cpu")
    def test_no_silent_liquid_backend(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);spec=p/"input.json";spec.write_text(json.dumps(fixture("liquid")))
            with self.assertRaisesRegex(ValueError,"gas backend"):render_fluid(spec,p/"out.webm",gas_backend="openvdb-cpu")
