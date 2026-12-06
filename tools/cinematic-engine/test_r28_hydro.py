import unittest,tempfile,json
from pathlib import Path
import numpy as np
from coupled_hydro import CoupledWakeField
from hydro import BoatPath,WakeField
from plate import PlateScene
from test_r5 import item

class R28Hydro(unittest.TestCase):
    def wave(self,**kwargs):
        return CoupledWakeField(BoatPath(4,center=(2,2)),duration=4,width=5,length=5,coupling=kwargs)
    def test_equal_opposite(self):
        w=self.wave();q=w.state(.73)
        self.assertAlmostEqual(q["hullForce"]+q["waterReaction"],0)
        self.assertGreater(abs(q["hullForce"]),1e-8)
    def test_hull_changes_water(self):
        a,b=self.wave(hull_mass=10),self.wave(hull_mass=100)
        t=np.linspace(0,4,50);self.assertGreater(max(abs(a.state(x)["waterHeight"]-b.state(x)["waterHeight"]) for x in t),1e-4)
    def test_periodic(self):
        w=self.wave();self.assertEqual(w.state(0),w.state(4))
        np.testing.assert_allclose(w.sample(2.,2.,.25)[0],w.sample(2.,2.,4.25)[0])
    def test_height_velocity_consistency(self):
        w=self.wave();t=.7;e=1e-5
        a=w.sample(2.4,2.1,t-e)[0];b=w.sample(2.4,2.1,t+e)[0]
        self.assertAlmostEqual(float(w.sample(2.4,2.1,t)[2]),float((b-a)/(2*e)),places=4)
    def test_zero_forcing(self):
        w=CoupledWakeField(BoatPath(4),duration=4,amplitude=0,coupling={})
        self.assertEqual(w.state(1)["hullHeave"],0)
        self.assertEqual(w.state(1)["waterReaction"],0)
    def test_invalid_budget(self):
        with self.assertRaises(ValueError):self.wave(samples=4096)
        with self.assertRaises(ValueError):self.wave(spring=-1)
    def test_mesh_and_pose(self):
        w=self.wave();v,f,n=w.mesh(.7,12,10)
        self.assertTrue(np.isfinite(v).all());np.testing.assert_allclose(np.linalg.norm(n,axis=1),1)
        p,R=w.pose(.7);self.assertAlmostEqual(p[1],w.state(.7)["hullHeave"]-.1)
        np.testing.assert_allclose(R.T@R,np.eye(3),atol=1e-8)
    def test_plate_integration(self):
        import cv2 as cv
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);bg=p/"bg.png";cv.imwrite(str(bg),np.zeros((96,128,3),np.uint8))
            layer={"mode":"wave_mesh","shared_depth":True,"pbr":{"base_color":[.1,.3,.5],"roughness":.3},"waves":{"width":3,"length":3},"wake":{"boat":{"center":[1.5,1.5],"radius":.7},"coupling":{}},"nx":12,"nz":10,"position":[1.5,.4,3],"focal":75}
            (p/"recipe.json").write_text(json.dumps({"plate":item(bg),"layers":[layer]}))
            s=PlateScene(p/"recipe.json",128,96,4);self.assertIsInstance(s.layers[0]["wave"],CoupledWakeField)
            a=s.frame(0);self.assertGreater(a.sum(),0);np.testing.assert_array_equal(a,s.frame(4));self.assertFalse(np.array_equal(a,s.frame(.5)))
