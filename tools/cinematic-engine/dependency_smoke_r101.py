"""Small CPU-only numerical/media compatibility test; no GPU initialization."""
import importlib.metadata as md
import json
import sys
import unittest
from io import BytesIO

class Dependencies(unittest.TestCase):
    def test_numeric(self):
        import numpy as np
        from scipy.interpolate import interp1d
        self.assertAlmostEqual(float(interp1d([0.,1.],[0.,2.])(.5)),1.)
        np.testing.assert_allclose(np.linalg.solve([[2.,0.],[0.,4.]],[4.,8.]),[2.,2.])
    def test_image(self):
        import numpy as np
        import cv2
        from PIL import Image
        im=np.zeros((16,16,3),dtype=np.uint8)
        im[:,:,0]=64
        success,encoded=cv2.imencode('.png',im)
        self.assertTrue(success)
        np.testing.assert_array_equal(cv2.imdecode(encoded,cv2.IMREAD_COLOR),im)
        out=BytesIO()
        Image.fromarray(im).save(out,format='WEBP',lossless=True)
        out.seek(0)
        np.testing.assert_array_equal(np.asarray(Image.open(out)),im)
    def test_mesh(self):
        import trimesh
        mesh=trimesh.creation.box(extents=[1,2,3])
        self.assertAlmostEqual(mesh.volume,6.)
        self.assertTrue(mesh.is_watertight)

if __name__=='__main__':
    print(json.dumps({'python':sys.version.split()[0],'packages':{n:md.version(n) for n in ('numpy','scipy','Pillow','opencv-python','trimesh')},'scope':'CPU dependency smoke only'},indent=2),flush=True)
    unittest.main(verbosity=2)
