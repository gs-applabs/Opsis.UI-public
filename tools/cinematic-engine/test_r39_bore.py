import unittest,tempfile,json
from pathlib import Path
import numpy as np
from shallow_bore import BoreField,advance,star_state,energy
from plate import PlateScene
from test_r5 import item

class R39Bore(unittest.TestCase):
    def test_constant_state(self):
        q=np.tile([1.,.2],(64,1));np.testing.assert_array_equal(advance(q,.1,.005),q)
    def test_cfl(self):
        with self.assertRaisesRegex(ValueError,"CFL"):advance(np.tile([1.,0.],(64,1)),.1,1)
    def test_mass_momentum_energy(self):
        s=BoreField(duration=2,cells=128,frames=32)
        np.testing.assert_allclose(s.cache[:,:,0].sum(1),s.cache[0,:,0].sum(),atol=1e-9)
        np.testing.assert_allclose(s.cache[:,:,1].sum(1),0,atol=1e-9)
        self.assertLess(s.final_energy,s.initial_energy);self.assertGreater(s.cache[:,:,0].min(),0)
    def test_exact_dam_break(self):
        s=BoreField(width=40,duration=1,cells=512,frames=24,left_depth=1,right_depth=.25,playback="forward")
        h,u,shock=star_state(1,.25)
        # Compare between the rarefaction tail and shock, before periodic interaction.
        x=20+(u-np.sqrt(9.81*h)+shock)/2
        q=s.cache[-1];i=int(x/s.dx)
        self.assertAlmostEqual(q[i,0],h,delta=.035);self.assertAlmostEqual(q[i,1]/q[i,0],u,delta=.16)
        # Numerically measured shock location against Rankine-Hugoniot speed.
        xs=(np.arange(512)+.5)*s.dx;front=xs[(xs>20)&(xs<30)&(q[:,0]>(h+.25)/2)].max()
        self.assertAlmostEqual(front,20+shock,delta=.35)
    def test_foam_and_loop(self):
        s=BoreField(duration=4,cells=128,frames=48)
        x=np.linspace(0,s.width,128);z=np.zeros_like(x)
        a,n,v=s.sample(x,z,.6);b,_,rev=s.sample(x,z,3.4)
        np.testing.assert_allclose(a,b,atol=1e-12);np.testing.assert_allclose(v,-rev,atol=1e-12)
        np.testing.assert_allclose(s.sample(x,z,0)[0],s.sample(x,z,4)[0]);np.testing.assert_allclose(np.linalg.norm(n,axis=1),1)
        self.assertGreater(s.wake(x,z,.6)[1].max(),0)
    def test_budget(self):
        for kw in ({"cells":1024},{"frames":241},{"right_depth":0},{"playback":"auto"}):
            with self.assertRaises(ValueError):BoreField(**kw)
    def test_forward_not_looped(self):
        s=BoreField(duration=1,frames=16,playback="forward")
        self.assertFalse(np.array_equal(s.sample(6,0,0)[0],s.sample(6,0,1)[0]))
        np.testing.assert_allclose(s.sample(6,0,1)[0],s.sample(6,0,2)[0])
    def test_plate(self):
        import cv2 as cv
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);bg=p/"bg.png";cv.imwrite(str(bg),np.zeros((96,128,3),np.uint8))
            l={"mode":"wave_mesh","shared_depth":True,"pbr":{"base_color":[.1,.3,.5],"roughness":.3},"waves":{"model":"bore","width":3,"length":3,"cells":64,"frames":16},"foam":True,"nx":24,"nz":10,"position":[1.5,.4,3],"focal":75}
            (p/"recipe.json").write_text(json.dumps({"plate":item(bg),"layers":[l]}))
            s=PlateScene(p/"recipe.json",128,96,4);self.assertIsInstance(s.layers[0]["wave"],BoreField)
            a=s.frame(0);self.assertGreater(a.sum(),0);self.assertFalse(np.array_equal(a,s.frame(.5)));np.testing.assert_array_equal(a,s.frame(4))
