import json,tempfile,unittest,subprocess
from pathlib import Path
from unittest.mock import patch
from mantaflow_backend import validate_fluid,bake

def fixture(kind="liquid"):
    return {"kind":kind,"frames":6,"resolution":24,"source":{"center":[0,0,.7 if kind=="liquid" else -1],"size":[.8,.8,.8]},"obstacle":{"center":[0,0,-.8],"size":[1.2,1.2,.3]} if kind=="liquid" else None}

class R27FluidContract(unittest.TestCase):
    def test_validate_modes(self):
        for kind in ("liquid","smoke","fire"):self.assertEqual(validate_fluid(fixture(kind))["kind"],kind)
    def test_outside_domain(self):
        d=fixture();d["source"]["center"]=[0,0,3]
        with self.assertRaises(ValueError):validate_fluid(d)
    def test_budget(self):
        d=fixture();d["frames"]=120;d["resolution"]=64
        with self.assertRaises(ValueError):validate_fluid(d)
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as t:
            out=Path(t)/"a.zip";out.write_bytes(b"old")
            with self.assertRaises(FileExistsError):bake("missing",out)
    def test_missing_cache(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);spec=p/"input.json";spec.write_text(json.dumps(fixture()));exe=p/"blender";exe.write_text("mock")
            def fake(cmd,cwd,log,timeout,cpu_only=False):
                self.assertTrue(cpu_only)
                a=cmd[cmd.index("--")+1:];Path(a[2]).write_text(json.dumps({"kind":"liquid","frames":6,"resolution":24,"bakeFinished":True}))
                return subprocess.CompletedProcess(cmd,0,"","")
            with patch("mantaflow_backend.bounded",side_effect=fake):
                with self.assertRaisesRegex(ValueError,"cache"):bake(spec,p/"out.zip",exe)
            self.assertFalse((p/"out.zip").exists())
