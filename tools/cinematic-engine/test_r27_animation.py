import json,tempfile,unittest,subprocess
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from cycles_animation import validate_animation,render_animation
from test_r26_cycles import fixture

def animation():
    return {"scene":fixture(),"frames":4,"fps":4,"tracks":[{"object":0,"cycles":1,"translation":[.5,0,0],"rotationAxes":[0,0,1]}]}

class R27Animation(unittest.TestCase):
    def test_validate(self):self.assertEqual(validate_animation(animation())["frames"],4)
    def test_duplicate(self):
        d=animation();d["tracks"]*=2
        with self.assertRaises(ValueError):validate_animation(d)
    def test_invalid_budget(self):
        d=animation();d["frames"]=1801
        with self.assertRaises(ValueError):validate_animation(d)
    def test_actual_encoding_mock_render(self):
        import cycles_animation as ca
        real=ca.bounded
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);spec=p/"input.json";spec.write_text(json.dumps(animation()));exe=p/"blender";exe.write_text("mock")
            def fake(cmd,cwd,log,timeout,cpu_only=False):
                if Path(cmd[0]).resolve()==exe.resolve():
                    a=cmd[cmd.index("--")+1:]
                    for i in range(4):Image.new("RGB",(64,64),(30+i*20,40,50)).save(Path(a[1])/f"{i:08d}.png")
                    Path(a[2]).write_text(json.dumps({"engine":"CYCLES","device":"CPU","renderedFrames":4}))
                    return subprocess.CompletedProcess(cmd,0,"","")
                return real(cmd,cwd,log,timeout,cpu_only)
            with patch("cycles_animation.bounded",side_effect=fake):r=render_animation(spec,p/"out.webm",exe,width=64,height=64)
            self.assertEqual(r["decodedFrames"],4);self.assertEqual(r["cadence"]["timestampCount"],4);self.assertFalse(r["interpolated"]);self.assertFalse(r["approved"])
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);out=p/"out.webm";out.write_bytes(b"old")
            with self.assertRaises(FileExistsError):render_animation("missing",out)
