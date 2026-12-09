import json,tempfile,unittest,subprocess
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from cycles_scene import validate_scene,render

def fixture():
    v=[[-.5,-.5,-.5],[.5,-.5,-.5],[.5,.5,-.5],[-.5,.5,-.5],[-.5,-.5,.5],[.5,-.5,.5],[.5,.5,.5],[-.5,.5,.5]]
    f=[[0,2,1],[0,3,2],[4,5,6],[4,6,7],[0,1,5],[0,5,4],[1,2,6],[1,6,5],[2,3,7],[2,7,6],[3,0,4],[3,4,7]]
    def obj(pos,glass,color):return {"vertices":v,"faces":f,"position":pos,"glass":glass,"ior":1.45,"color":color}
    return {"camera":{"position":[4,-6,3],"target":[0,0,0]},"objects":[obj([-.6,0,0],True,[.9,.95,1]),obj([.6,.2,0],True,[1,.9,.8]),obj([0,1.3,0],False,[.8,.15,.1])],"lights":[{"position":[1,-3,4],"power":800}]}

class R26CyclesContract(unittest.TestCase):
    def test_validate(self):self.assertEqual(len(validate_scene(fixture())["objects"]),3)
    def test_invalid_face(self):
        d=fixture();d["objects"][0]["faces"]=[[0,1,99]]
        with self.assertRaises(ValueError):validate_scene(d)
    def test_no_blend_or_script(self):
        d=fixture();d["python"]="anything"
        with self.assertRaises(ValueError):validate_scene(d)
    def test_hip_cpu_guard(self):
        with patch.dict("os.environ",{"OPSIS_CPU_ONLY":"1"}):
            with self.assertRaisesRegex(ValueError,"CPU-only"):render("x","y.webp",device="HIP")
    def test_output_contract(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);spec=p/"scene.json";spec.write_text(json.dumps(fixture()));exe=p/"blender";exe.write_text("mock")
            def fake(cmd,cwd,log,timeout,cpu_only=False):
                self.assertTrue(cpu_only);self.assertIn("--disable-autoexec",cmd)
                a=cmd[cmd.index("--")+1:];Image.new("RGB",(64,64),(30,40,50)).save(a[1]);Path(a[2]).write_text(json.dumps({"engine":"CYCLES","device":"CPU","glassObjects":2}))
                return subprocess.CompletedProcess(cmd,0,"","")
            with patch("cycles_scene.bounded",side_effect=fake):r=render(spec,p/"out.webp",exe,width=64,height=64)
            self.assertFalse(r["approved"]);self.assertTrue((p/"out.json").is_file())
