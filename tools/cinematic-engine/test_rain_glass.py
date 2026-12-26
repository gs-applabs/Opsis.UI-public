import tempfile,unittest
from pathlib import Path
import numpy as np
from rain_glass import RainGlass
from make_rain_glass_source import make,backdrop
from plate import PlateScene

class RainGlassTests(unittest.TestCase):
    def test_exact_endpoint_independent_motion_and_mask(self):
        image=backdrop(640,360);m=np.ones((360,640),np.float32);m[:90]=0
        effect=RainGlass(m);a=effect.apply(image,0,30);b=effect.apply(image,6,30)
        np.testing.assert_array_equal(a,effect.apply(image,30,30))
        np.testing.assert_array_equal(a[:90],image[:90])
        np.testing.assert_array_equal(b[:90],image[:90])
        self.assertFalse(np.array_equal(a,b))
        self.assertFalse(np.array_equal(b[90:],image[90:]))
        self.assertFalse(np.array_equal(a,effect.apply(image,15,30)))
    def test_mask_and_bounds(self):
        image=backdrop(640,360);m=np.zeros((360,640),np.float32)
        np.testing.assert_array_equal(RainGlass(m).apply(image,3,30),image)
        for kwargs in ({'count':97},{'ior':2.0},{'strength':float('nan')}):
            with self.assertRaises(ValueError):RainGlass(m,**kwargs)
        with self.assertRaises(ValueError):RainGlass(m).positions(0,0)
    def test_real_recipe_through_existing_plate_scene(self):
        with tempfile.TemporaryDirectory() as d:
            recipe=make(Path(d)/'scene','diagnostic')
            s=PlateScene(recipe,640,360,30)
            a=s.frame(2.5)
            np.testing.assert_array_equal(a,s.frame(32.5))
            np.testing.assert_array_equal(a,RainGlass(np.ones((360,640),np.float32)).apply(backdrop(640,360),2.5,30))
            self.assertFalse(np.array_equal(a,s.frame(17.5)))
    def test_each_birth_wrap_is_offscreen(self):
        e=RainGlass(np.ones((360,640),np.float32))
        for i,(x,b,r,k,drift,phi,bead) in enumerate(e.drops):
            t=(1-b)*30/k
            for dt in (-.00001,.00001):
                _,y,rr,aspect=e.positions(t+dt,30)[i]
                self.assertTrue(y+rr*aspect<0 or y-rr*aspect>360)

if __name__=='__main__':unittest.main()
