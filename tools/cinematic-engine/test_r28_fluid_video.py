import json,tempfile,unittest,subprocess
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from fluid_video import render_fluid
from test_r27_fluid import fixture

class R28FluidVideo(unittest.TestCase):
    def test_bad_budget(self):
        with self.assertRaises(ValueError):render_fluid("x","y.webm",width=65)
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as t:
            out=Path(t)/"a.webm";out.write_bytes(b"old")
            with self.assertRaises(FileExistsError):render_fluid("missing",out)
    def test_missing_evidence(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);spec=p/"input.json";spec.write_text(json.dumps(fixture()));exe=p/"blender";exe.write_text("mock")
            with patch("fluid_video.bounded",return_value=subprocess.CompletedProcess([],1,"fail","")):
                with self.assertRaises(RuntimeError):render_fluid(spec,p/"out.webm",exe,width=64,height=64)
            self.assertFalse((p/"out.webm").exists())
    def test_real_encoding_contract(self):
        import fluid_video as fv
        real=fv.bounded
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);spec=p/"input.json";d=fixture();spec.write_text(json.dumps(d));exe=p/"blender";exe.write_text("mock")
            def fake(cmd,cwd,log,timeout,cpu_only=False):
                if Path(cmd[0]).resolve()==exe.resolve():
                    a=cmd[cmd.index("--")+1:];cache=Path(a[1]);frames=Path(a[3])
                    for k in ("data","mesh"):(cache/k).mkdir()
                    for i in range(d["frames"]):
                        for k in ("data","mesh"):(cache/k/f"{i:04d}.bin").write_bytes(b"mock")
                        Image.new("RGB",(64,64),(30+i*20,40,50)).save(frames/f"{i:08d}.png")
                    Path(a[2]).write_text(json.dumps({"kind":"liquid","frames":d["frames"],"resolution":d["resolution"],"bakeFinished":True,"renderedFrames":d["frames"],"renderEngine":"CYCLES","renderDevice":"CPU"}))
                    return subprocess.CompletedProcess(cmd,0,"","")
                return real(cmd,cwd,log,timeout,cpu_only)
            with patch("fluid_video.bounded",side_effect=fake):r=render_fluid(spec,p/"out.webm",exe,width=64,height=64)
            self.assertEqual(r["decodedFrames"],6);self.assertEqual(r["nativeFps"],24);self.assertEqual(r["cadence"]["timestampCount"],6);self.assertFalse(r["approved"])
