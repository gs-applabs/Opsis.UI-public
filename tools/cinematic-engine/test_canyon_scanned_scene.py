import hashlib,io,json,tempfile,unittest,copy
from pathlib import Path
from PIL import Image
from canyon_scanned_scene import acquire,build,ASSETS,SLOTS
from cycles_animation import validate_animation

class CanyonSceneTest(unittest.TestCase):
    def fixture(self,root):
        b=io.BytesIO();Image.new("RGB",(2048,2048),(125,100,78)).save(b,"JPEG");data=b.getvalue()
        item={"url":"https://dl.polyhaven.org/test.jpg","size":len(data),"md5":hashlib.md5(data,usedforsecurity=False).hexdigest()}
        raw=json.dumps({"Diffuse":{"2k":{"jpg":item}},"Rough":{"2k":{"jpg":item}},"nor_gl":{"2k":{"jpg":item}}}).encode()
        acquire(root,lambda url,limit:raw if "api.polyhaven.com" in url else data)
        return build(root)
    def test_scanned_material_recipe_and_stationary_rocks(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"source";a=self.fixture(root)
            self.assertEqual(len(json.loads((root/"source-receipt.json").read_text())["files"]),6)
            self.assertEqual(len(a["scene"]["objects"]),4)
            self.assertEqual([t["object"] for t in a["tracks"]],[3])
            self.assertTrue(a["scene"]["objects"][3]["glass"])
            self.assertEqual(a["scene"]["objects"][3]["ior"],1.333)
            self.assertTrue(all("pbr" in o for o in a["scene"]["objects"][:3]))
            self.assertEqual(a,build(root))
    def test_surface_wave_cannot_animate_rocks_or_rigid_translation(self):
        with tempfile.TemporaryDirectory() as d:
            a=self.fixture(Path(d)/"source")
            bad=copy.deepcopy(a);bad["tracks"][0]["object"]=0
            with self.assertRaises(ValueError):validate_animation(bad)
            a["tracks"][0]["translation"]=[0,0,.1]
            with self.assertRaises(ValueError):validate_animation(a)
    def test_provider_rejects_bad_checksum(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"source"
            item={"url":"https://dl.polyhaven.org/test.jpg","size":1,"md5":"0"*32}
            raw=json.dumps({"Diffuse":{"2k":{"jpg":item}}}).encode()
            with self.assertRaises(ValueError):acquire(p,lambda url,limit:raw if "api.polyhaven.com" in url else b"x")
            self.assertFalse(p.exists())

    def test_water_perimeter_fixed_and_weights_bounded(self):
        with tempfile.TemporaryDirectory() as d:
            a=self.fixture(Path(d)/'source');w=a['tracks'][0]['surfaceWave']['weights']
            self.assertEqual(len(w),37*101)
            self.assertTrue(all(w[j*37]==w[j*37+36]==0 for j in range(101)))
            self.assertTrue(all(x==0 for x in w[:37]+w[-37:]))
            self.assertEqual(max(w),1)
            w[50]=2
            with self.assertRaises(ValueError):validate_animation(a)
