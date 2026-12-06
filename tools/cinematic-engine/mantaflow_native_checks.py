import json,tempfile,unittest
from pathlib import Path
from mantaflow_backend import bake
from test_r27_fluid import fixture

class MantaflowNative(unittest.TestCase):
    def check_kind(self,kind):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);spec=p/"input.json";spec.write_text(json.dumps(fixture(kind)))
            r=bake(spec,p/"simulation.zip",timeout=300)
            self.assertTrue(r["simulationEvidence"]["bakeFinished"]);self.assertGreater(r["cacheBytes"],0)
            self.assertFalse(r["physicalValidation"]);self.assertFalse(r["approved"])
    def test_liquid(self):self.check_kind("liquid")
    def test_fire(self):self.check_kind("fire")
    def check_render(self,kind):
        from fluid_video import render_fluid
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);spec=p/"input.json";d=fixture(kind);d["frames"]=12
            if kind=="fire":d["source"]["size"]=[1.2,1.2,1.2];d["source"]["center"]=[0,0,-.8]
            spec.write_text(json.dumps(d))
            r=render_fluid(spec,p/"simulation.webm",width=96,height=64,samples=8,deadline=600)
            self.assertEqual(r["decodedFrames"],12);self.assertEqual(r["cadence"]["timestampCount"],12);self.assertGreater(r["changedFrames"],0)
            self.assertFalse(r["approved"]);self.assertFalse(r["physicalValidation"])
            if kind=="liquid":self.assertGreater(max(x.get("meshVertices",0) for x in r["simulationEvidence"]["fluidSamples"]),8)
            else:self.assertTrue(all("density" in x.get("grids",[]) for x in r["simulationEvidence"]["fluidSamples"]))
    def test_render_liquid(self):self.check_render("liquid")
    def test_render_fire(self):self.check_render("fire")
if __name__=="__main__":unittest.main(verbosity=2)
