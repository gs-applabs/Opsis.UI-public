import copy,hashlib,io,json,tempfile,unittest
from pathlib import Path
from PIL import Image
from canyon_scanned_scene import acquire
from firefly_scanned_scene import ASSETS,build
from cycles_animation import validate_animation
from cycles_scene import validate_scene

class FireflySceneTests(unittest.TestCase):
    def fixture(self,root):
        b=io.BytesIO();Image.new("RGB",(2048,2048),(85,75,60)).save(b,"JPEG");data=b.getvalue()
        item={"url":"https://dl.polyhaven.org/test.jpg","size":len(data),"md5":hashlib.md5(data,usedforsecurity=False).hexdigest()}
        raw=json.dumps({k:{"2k":{"jpg":item}} for k in ("Diffuse","Rough","nor_gl")}).encode()
        acquire(root,lambda url,limit:raw if "api.polyhaven.com" in url else data,assets=ASSETS)
        return build(root)
    def test_scanned_woodland_deterministic_and_bounded(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"source";a=self.fixture(root)
            self.assertEqual(a,build(root))
            self.assertEqual(len(a["scene"]["objects"]),16)
            self.assertEqual(len(a["tracks"]),14)
            self.assertEqual([x["object"] for x in a["tracks"]],list(range(2,16)))
            self.assertTrue(all("pbr" in o for o in a["scene"]["objects"][:2]))
            self.assertTrue(all("emission" in o for o in a["scene"]["objects"][2:]))
    def test_orbit_cannot_move_trunks_or_ground(self):
        with tempfile.TemporaryDirectory() as d:
            a=self.fixture(Path(d)/"source");a["tracks"][0]["object"]=1
            with self.assertRaises(ValueError):validate_animation(a)
    def test_emission_and_motion_budgets(self):
        with tempfile.TemporaryDirectory() as d:
            a=self.fixture(Path(d)/"source")
            b=copy.deepcopy(a);b["scene"]["objects"][2]["emission"]=1000
            with self.assertRaises(ValueError):validate_scene(b["scene"])
            b=copy.deepcopy(a);b["tracks"][0]["orbit"]["radius"]=[3,0,0]
            with self.assertRaises(ValueError):validate_animation(b)
    def test_unreviewed_asset_set_refused(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):acquire(Path(d)/"source",assets=("arbitrary",))

    def test_integrated_flight_clearance(self):
        from living_forest_scene import verify_clearance
        from fauna_models import SOURCE,LICENSE,CREDIT
        bird={"asset":"barn-owl","sha256":"a"*64,"source":SOURCE,"license":LICENSE,"credit":CREDIT,"center":[0,1.8,2.45],"radius":[.55,1.1,.12],"cycles":1,"phase":-1.1,"clip":"Fly"}
        self.assertGreater(verify_clearance(bird,[{"placements":[[9,9,0,3,0]]}]),1.15)
        with self.assertRaises(ValueError):verify_clearance(bird,[{"placements":[[0,1.8,0,4,0]]}])
        with self.assertRaises(ValueError):verify_clearance(bird,[],lambda x,y:2.0)
