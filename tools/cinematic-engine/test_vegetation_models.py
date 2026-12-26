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
            models[0]["wind"]=.02
            with self.assertRaises(ValueError):validate(models)
            models[0]["wind"]=0;models[2]["wind"]=.14
            with self.assertRaises(ValueError):validate(models)
        self.assertEqual(wind_weight(.12),0)
        self.assertEqual(wind_weight(1),1)
        self.assertLess(wind_weight(.5),wind_weight(.8))

    def test_variant_inventory_and_spatial_selection(self):
        from nature_catalog import variant_names,variant_index
        names=["pine_sapling_small_"+x for x in "cba"]
        self.assertEqual(variant_names("pine_sapling_small",names),sorted(names))
        with self.assertRaises(ValueError):variant_names("pine_sapling_small",names[:2])
        values=[variant_index(i*.37,i*.21,i,17) for i in range(100)]
        self.assertGreater(len(set(values)),12)
        self.assertEqual(values,[variant_index(i*.37,i*.21,i,17) for i in range(100)])
    def test_leaf_mask_never_moves_bark_or_shared_vertices(self):
        from nature_catalog import foliage_vertices
        self.assertEqual(foliage_vertices([("pine_sapling_small_bark",[0,1,2]),("pine_sapling_small_twig",[2,3,4])]),{3,4})
        with self.assertRaises(ValueError):foliage_vertices([("unknown",[0,1])])

    def test_forest_set_and_spatial_wind(self):
        from nature_catalog import FOREST,phase_group,phase_angle
        with tempfile.TemporaryDirectory() as d:
            models=acquire(Path(d)/"vegetation",self.fixture(),assets=FOREST)
            for m in models:m["placements"]=[[0,0,0,.2,0]]
            models[2]["placements"]*=240
            self.assertEqual(len(validate(models)),5)
            models[4]["wind"]=.01
            with self.assertRaises(ValueError):validate(models)
        self.assertEqual({phase_group(i*.73,i*.31) for i in range(30)},{0,1,2})
        self.assertEqual(len({phase_angle(i) for i in range(3)}),3)
        with self.assertRaises(ValueError):phase_angle(3)

    def test_mature_glb_converts_and_rejects_external_resources(self):
        import struct
        from mature_tree_models import convert
        def pack(d):
            j=json.dumps(d).encode();j+=b" "*(-len(j)%4)
            buf=b"0000"
            return struct.pack("<4sII",b"glTF",2,12+8+len(j)+8+len(buf))+struct.pack("<II",len(j),0x4e4f534a)+j+struct.pack("<II",len(buf),0x004e4942)+buf
        d={"asset":{"version":"2.0"},"meshes":[{"primitives":[{"attributes":{"POSITION":0}}]}],"accessors":[{"count":3000}],"buffers":[{"byteLength":4}]}
        files,info=convert(pack(d))
        self.assertEqual(info["triangles"],1000)
        self.assertEqual(dependencies(files["model.gltf"]),{"model.bin"})
        d["buffers"][0]["uri"]="https://example.com/a.bin"
        with self.assertRaises(ValueError):convert(pack(d))
    def test_mature_set_keeps_tree_static(self):
        from mature_tree_models import PAGE
        from nature_catalog import MATURE_FOREST
        with tempfile.TemporaryDirectory() as d:
            models=acquire(Path(d)/"vegetation",self.fixture(),assets=MATURE_FOREST[:-1])
            for m in models:m["placements"]=[[0,0,0,.2,0]]
            models.append({"asset":"scots_pine_v1","source":PAGE,"license":"CC0-1.0","files":{"model.gltf":"a"*64,"model.bin":"b"*64},"placements":[[2,4,0,16,0]],"wind":0})
            self.assertEqual(len(validate(models)),6)
            models[-1]["wind"]=.01
            with self.assertRaises(ValueError):validate(models)
