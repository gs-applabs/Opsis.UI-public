import hashlib,json,tempfile,unittest
from pathlib import Path
from vegetation_models import ASSETS,acquire,dependencies,validate,stage_models

class VegetationTests(unittest.TestCase):
    def fixture(self):
        blob=b"test-model-buffer"
        gltf=json.dumps({"asset":{"version":"2.0"},"meshes":[{}],"buffers":[{"uri":"model.bin","byteLength":len(blob)}]}).encode()
        def info(raw,name):
            return {"url":"https://dl.polyhaven.org/"+name,"size":len(raw),"md5":hashlib.md5(raw,usedforsecurity=False).hexdigest()}
        metadata=json.dumps({"gltf":{"1k":{"gltf":{**info(gltf,"model.gltf"),"include":{"model.bin":info(blob,"model.bin")}}}}}).encode()
        return lambda url,limit:metadata if "api.polyhaven.com" in url else gltf if url.endswith(".gltf") else blob
    def test_acquire_and_stage(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);models=acquire(root/"vegetation",self.fixture())
            for m in models:m["placements"]=[[0,0,0,2,0]]
            validate(models);stage_models(models,root,root/"stage")
            self.assertEqual((root/"stage/vegetation/pine_sapling_small/model.bin").read_bytes(),b"test-model-buffer")
    def test_tampering_refused(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);models=acquire(root/"vegetation",self.fixture())
            for m in models:m["placements"]=[[0,0,0,2,0]]
            (root/"vegetation/fern_02/model.bin").write_bytes(b"tampered")
            with self.assertRaises(ValueError):stage_models(models,root,root/"stage")
    def test_uri_escape_refused(self):
        for path in ("../secret.bin","https://example.com/a.bin","/root.bin","%2e%2e/a.bin","data:bad"):
            raw=json.dumps({"asset":{"version":"2.0"},"meshes":[{}],"buffers":[{"uri":path}]}).encode()
            with self.assertRaises(ValueError):dependencies(raw)
    def test_animated_model_refused(self):
        with self.assertRaises(ValueError):dependencies(b'{"asset":{"version":"2.0"},"meshes":[{}],"animations":[{}]}')

    def test_curated_extended_set(self):
        from nature_catalog import WOODLAND
        with tempfile.TemporaryDirectory() as d:
            models=acquire(Path(d)/"vegetation",self.fixture(),assets=WOODLAND)
            for m in models:m["placements"]=[[0,0,0,.2,0]]
            self.assertEqual(len(validate(models)),4)
    def test_unknown_asset_set_refused(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):acquire(Path(d)/"vegetation",self.fixture(),assets=("unknown",))

    def test_rooted_wind_budget(self):
        from nature_catalog import WOODLAND,wind_weight
        with tempfile.TemporaryDirectory() as d:
            models=acquire(Path(d)/"vegetation",self.fixture(),assets=WOODLAND)
            for m in models:m["placements"]=[[0,0,0,.2,0]]
            models[2]["wind"]=.13;validate(models)
            models[0]["wind"]=.01
            with self.assertRaises(ValueError):validate(models)
            models[0]["wind"]=0;models[2]["wind"]=.14
            with self.assertRaises(ValueError):validate(models)
        self.assertEqual(wind_weight(.12),0)
        self.assertEqual(wind_weight(1),1)
        self.assertLess(wind_weight(.5),wind_weight(.8))
