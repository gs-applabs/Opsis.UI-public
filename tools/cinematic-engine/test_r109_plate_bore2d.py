import json,tempfile,unittest
from pathlib import Path
import numpy as np
from bore2d import Bore2D
from plate import PlateScene
from test_r5 import item

class R109Plate(unittest.TestCase):
    def test_wave_mesh(self):
        import cv2 as cv
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);bg=p/'bg.png';cv.imwrite(str(bg),np.zeros((96,128,3),np.uint8))
            layer={'mode':'wave_mesh','shared_depth':True,'pbr':{'base_color':[.1,.3,.5],'roughness':.3},'waves':{'model':'bore2d','width':3,'length':3,'cells_x':32,'cells_z':32,'frames':16},'foam':True,'nx':24,'nz':16,'position':[1.5,.4,3],'focal':75}
            (p/'recipe.json').write_text(json.dumps({'plate':item(bg),'layers':[layer]}))
            s=PlateScene(p/'recipe.json',128,96,4);self.assertIsInstance(s.layers[0]['wave'],Bore2D)
            a=s.frame(0);self.assertGreater(a.sum(),0);self.assertFalse(np.array_equal(a,s.frame(.5)));np.testing.assert_array_equal(a,s.frame(4))
