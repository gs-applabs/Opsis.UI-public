import unittest
from unittest.mock import patch
import numpy as np
from environment import Environment
from pbr_scene import Material,PBRScene
from vulkan_composite import batches,environment_payload
from renderer_dispatch import render_scene

def fixture(mat=None,env=None):
    s=PBRScene(64,64,40,light=(0,0,-1),shadow_size=64,environment=env)
    s.add([[-1,-1,3],[1,-1,3],[0,1,3]],[[0,1,2]],mat or Material(),[[0,0],[1,0],[.5,1]],normals=[[0,0,1]]*3)
    return s
class R36Renderer(unittest.TestCase):
    def test_imported_tangent(self):
        m=Material(normal_texture=np.ones((2,2,3)),tangents=np.array([[1.,0,0,-1]]*3))
        b,_=batches(fixture(m));np.testing.assert_allclose(b[0][0][:,26:30],[[1,0,0,-1]]*3)
    def test_transformed_tangent_regenerated(self):
        m=Material(normal_texture=np.ones((2,2,3)),tangents=np.array([[1.,0,0,1]]*3),texture_transforms={"normal_texture":{"rotation":.5}})
        b,_=batches(fixture(m));np.testing.assert_array_equal(b[0][0][:,26:30],0)
    def test_hdr_payload(self):
        e=Environment(np.full((8,16,3),2.),strength=.6,yaw=.4)
        levels,q=environment_payload(e)
        np.testing.assert_allclose(q[:9,:3],e.sh,rtol=1e-6,atol=1e-7)
        np.testing.assert_allclose(q[9],[np.cos(.4),np.sin(.4),.6,2])
        self.assertEqual(levels[0].dtype,np.float16);self.assertEqual(float(levels[0][0,0,0]),2)
    def test_no_environment(self):
        l,q=environment_payload(None);self.assertEqual(float(q[9,2]),0);self.assertEqual(len(l),1)
    def test_bad_environment(self):
        with self.assertRaises(ValueError):environment_payload(object())
    def test_dispatch_cpu(self):
        s=fixture();bg=np.zeros((64,64,3),np.uint8)
        a,z,r=render_scene(s,bg);b,d=s.render(bg);np.testing.assert_array_equal(a,b);np.testing.assert_allclose(z,d);self.assertEqual(r["backend"],"CPU PBR")
    def test_dispatch_no_fallback(self):
        with patch("vulkan_composite.render_composite",side_effect=RuntimeError("unavailable")):
            with self.assertRaisesRegex(RuntimeError,"unavailable"):render_scene(fixture(),np.zeros((64,64,3),np.uint8),"vulkan-software")
        with self.assertRaises(ValueError):render_scene(fixture(),np.zeros((64,64,3),np.uint8),"auto")

    def test_plate_dispatch(self):
        import json,tempfile
        from pathlib import Path
        import cv2 as cv
        from plate import PlateScene
        from test_r5 import item
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);bg=p/"bg.png";cv.imwrite(str(bg),np.zeros((96,128,3),np.uint8))
            layer={"mode":"wave_mesh","shared_depth":True,"pbr":{"base_color":[.1,.3,.5],"roughness":.3},"waves":{"width":3,"length":3},"nx":12,"nz":10,"position":[1.5,.4,3],"focal":75}
            recipe=p/"recipe.json";recipe.write_text(json.dumps({"plate":item(bg),"layers":[layer],"renderer_backend":"vulkan-software","renderer_transparency":"per-pixel","renderer_fragment_capacity":4}))
            scene=PlateScene(recipe,128,96,4)
            with patch("vulkan_composite.render_composite",return_value=(np.full((96,128,3),33,np.uint8),np.full((96,128),np.inf),{"backend":"test"})) as call:
                im=scene.frame(.5);self.assertEqual(call.call_args.args[2],"software");self.assertEqual(call.call_args.kwargs["transparency"],"per-pixel");self.assertEqual(call.call_args.kwargs["capacity"],4);np.testing.assert_array_equal(im,33);self.assertEqual(scene.last_renderer_reports[0]["backend"],"test")
            with patch("vulkan_composite.render_composite",side_effect=RuntimeError("no adapter")):
                with self.assertRaisesRegex(RuntimeError,"no adapter"):scene.frame(1)
            self.assertEqual(scene.last_renderer_reports,[])
    def test_plate_invalid_backend(self):
        import json,tempfile
        from pathlib import Path
        from plate import PlateScene
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"recipe.json";p.write_text(json.dumps({"renderer_backend":"auto"}))
            # Plate image is read before renderer validation, so supply a valid image.
            import cv2 as cv
            from test_r5 import item
            bg=p.with_suffix(".png");cv.imwrite(str(bg),np.zeros((64,64,3),np.uint8))
            p.write_text(json.dumps({"plate":item(bg),"renderer_backend":"auto"}))
            with self.assertRaisesRegex(ValueError,"invalid renderer"):PlateScene(p,64,64,4)

    def test_plate_bad_transparency(self):
        import json,tempfile
        from pathlib import Path
        import cv2 as cv
        from plate import PlateScene
        from test_r5 import item
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"recipe.json";bg=p.with_suffix(".png");cv.imwrite(str(bg),np.zeros((64,64,3),np.uint8))
            for options in ({"renderer_transparency":"per-pixel"},{"renderer_backend":"vulkan-software","renderer_fragment_capacity":0},{"renderer_backend":"vulkan-software","renderer_transparency":"auto"}):
                p.write_text(json.dumps({"plate":item(bg),**options}))
                with self.assertRaisesRegex(ValueError,"transparency"):PlateScene(p,64,64,4)
