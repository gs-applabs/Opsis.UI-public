"""Offline regression tests for existing Cycles scanned material admission."""
import copy,hashlib,tempfile,unittest
from pathlib import Path
from PIL import Image
from cycles_scene import validate_scene,stage_scanned_materials
from cycles_animation import validate_animation

def sample(root):
    p=root/"rock.png"
    Image.new("RGB",(8,8),(110,80,40)).save(p)
    texture={"path":"rock.png","sha256":hashlib.sha256(p.read_bytes()).hexdigest(),
             "source":"https://polyhaven.com/a/rock_face","license":"CC0-1.0"}
    return {"camera":{"position":[0,0,3],"target":[0,0,0]},
        "objects":[{"vertices":[[-1,-1,0],[1,-1,0],[0,1,0]],"faces":[[0,1,2]],
            "position":[0,0,0],"color":[.5,.5,.5],"ior":1.5,"glass":False,
            "pbr":{"roughness":.8,"uv":[[0,0],[1,0],[.5,1]],"textures":{"base_color":texture}}}],
        "lights":[{"position":[2,1,3],"power":100}]}

class ScannedMaterialTests(unittest.TestCase):
    def test_exact_pinned_texture_staging_and_legacy_scene(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);stage=root/"stage";stage.mkdir()
            doc=sample(root);validate_scene(doc)
            staged=stage_scanned_materials(doc,root,stage)
            name=staged["objects"][0]["pbr"]["textures"]["base_color"]["path"]
            self.assertEqual((stage/name).read_bytes(),(root/"rock.png").read_bytes())
            self.assertEqual(doc["objects"][0]["pbr"]["textures"]["base_color"]["path"],"rock.png")
            legacy=copy.deepcopy(doc);legacy["objects"][0].pop("pbr")
            self.assertEqual(validate_scene(legacy),legacy)
    def test_wrong_hash_and_unsafe_paths_refuse(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);stage=root/"stage";stage.mkdir();doc=sample(root)
            tex=doc["objects"][0]["pbr"]["textures"]["base_color"]
            tex["sha256"]="0"*64
            validate_scene(doc)
            with self.assertRaises(ValueError):stage_scanned_materials(doc,root,stage)
            tex["path"]="../rock.png"
            with self.assertRaises(ValueError):validate_scene(doc)
    def test_unlicensed_missing_uv_and_glass_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);doc=sample(root);obj=doc["objects"][0]
            bad=copy.deepcopy(doc);bad["objects"][0]["pbr"]["textures"]["base_color"]["license"]="unknown"
            with self.assertRaises(ValueError):validate_scene(bad)
            bad=copy.deepcopy(doc);bad["objects"][0]["pbr"]["uv"]=[]
            with self.assertRaises(ValueError):validate_scene(bad)
            obj["glass"]=True
            with self.assertRaises(ValueError):validate_scene(doc)
    def test_animation_reuses_existing_scene_validation(self):
        with tempfile.TemporaryDirectory() as d:
            doc=sample(Path(d))
            anim={"scene":doc,"frames":24,"fps":24,"tracks":[{"object":0,"cycles":1,"translation":[0,.1,0],"rotationAxes":[0,0,0]}]}
            self.assertEqual(validate_animation(anim),anim)
