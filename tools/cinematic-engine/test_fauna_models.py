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
