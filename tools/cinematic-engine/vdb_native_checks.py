import json,tempfile,unittest,os
from pathlib import Path
from test_r27_fluid import fixture
from fluid_video import render_fluid

class VDBNative(unittest.TestCase):
    def check_render(self,kind):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);spec=p/"input.json";d=fixture(kind);d["frames"]=12;d["source"]["size"]=[1.2,1.2,1.2];d["source"]["center"]=[0,0,-.8];spec.write_text(json.dumps(d))
            result=render_fluid(spec,p/"render.webm",width=96,height=64,deadline=600,gas_backend="openvdb-cpu",vdb_python=os.environ["OPSIS_VDB_PYTHON"])
            self.assertEqual(result["decodedFrames"],12);self.assertEqual(result["cadence"]["timestampCount"],12);self.assertGreater(result["changedFrames"],0)
            samples=result["simulationEvidence"]["fluidSamples"]
            self.assertGreater(max(x["densityMax"] for x in samples),0)
            self.assertGreater(len({x["vdbSHA256"] for x in samples}),1)
            if kind=="fire":self.assertGreater(max(x["flameMax"] for x in samples),0)
            self.assertFalse(result["approved"]);self.assertFalse(result["physicalValidation"])
    def test_fire(self):self.check_render("fire")
    def test_smoke(self):self.check_render("smoke")
if __name__=="__main__":unittest.main(verbosity=2)
