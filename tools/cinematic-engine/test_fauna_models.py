import hashlib,math,struct,json,unittest
from fauna_models import inspect,validate,position,SOURCE,LICENSE,CREDIT

class FaunaTests(unittest.TestCase):
    def model(self):
        return {"asset":"barn-owl","sha256":"a"*64,"source":SOURCE,"license":LICENSE,"credit":CREDIT,"center":[0,0,1.4],"radius":[.55,.65,.12],"cycles":1,"phase":.5,"clip":"Fly"}
    def test_closed_path_and_clearance(self):
        d=validate(self.model())
        a,ya=position(d,0);b,yb=position(d,1)
        for x,y in zip(a,b):self.assertAlmostEqual(x,y)
        self.assertAlmostEqual(math.sin(ya),math.sin(yb))
        self.assertGreater(min(position(d,i/100)[0][2] for i in range(100)),1.2)
    def test_unlicensed_or_unknown_model_refused(self):
        d=self.model();d["credit"]=""
        with self.assertRaises(ValueError):validate(d)
        d=self.model();d["clip"]="unknown"
        with self.assertRaises(ValueError):validate(d)
    def test_invalid_flight_clearance(self):
        d=self.model();d["center"][2]=.2
        with self.assertRaises(ValueError):validate(d)
    def test_glb_parser_rejects_external_resources(self):
        d={"asset":{"version":"2.0","copyright":"vinish.dev"},"buffers":[{"uri":"https://example.com/a.bin","byteLength":4}]}
        j=json.dumps(d).encode();j+=b" "*(-len(j)%4)
        blob=struct.pack("<4sII",b"glTF",2,12+8+len(j)+8+4)+struct.pack("<II",len(j),0x4e4f534a)+j+struct.pack("<II",4,0x004e4942)+b"0000"
        with self.assertRaises(ValueError):inspect(blob)
    def test_glb_parser_rejects_bad_header(self):
        with self.assertRaises(ValueError):inspect(b"x"*100)

    def test_multi_species_admission_and_ground_height(self):
        from fauna_catalog import CATALOG,spec
        for asset in CATALOG:
            s=spec(asset);d=self.model()
            d.update({k:s[k] for k in ("asset","source","license","credit")});d["clip"]=s["default"]
            if s["mode"]=="ground":
                d["center"][2]=0;d["radius"][2]=0
                validate(d)
                self.assertTrue(all(position(d,i/100)[0][2]==0 for i in range(101)))
                d["radius"][2]=.1
                with self.assertRaises(ValueError):validate(d)
            else:validate(d)
    def test_ground_idle_keeps_root_fixed(self):
        from fauna_catalog import spec
        s=spec("red-fox");d=self.model()
        d.update({k:s[k] for k in ("asset","source","license","credit")})
        d.update(center=[0,0,0],radius=[1,1,0],clip="Idle")
        validate(d)
        self.assertEqual(position(d,0),position(d,.5))
    def test_cross_species_source_refused(self):
        d=self.model();d["asset"]="white-stork"
        with self.assertRaises(ValueError):validate(d)

    def test_exact_scene_attribution(self):
        from scene_attribution import sources
        bird=self.model()
        tex={"source":"https://polyhaven.com/a/rock_2","sha256":"b"*64,"license":"CC0-1.0"}
        d={"objects":[{"pbr":{"textures":{"base_color":tex}}},{"pbr":{"textures":{"base_color":tex}}}],"fauna":bird}
        rows=sources(d)
        self.assertEqual(len(rows),2)
        self.assertEqual(len(rows[0]["uses"]),2)
        self.assertEqual(rows[1]["credit"],CREDIT)
        self.assertEqual(rows[1]["clip"],"Fly")
