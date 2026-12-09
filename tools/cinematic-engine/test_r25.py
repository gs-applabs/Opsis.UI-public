import json,tempfile,unittest,subprocess
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from offline_ai import digest
from ncnn_backend import enhance,verify_bundle,SOURCES

class R25Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.p=Path(self.temp.name);self.root=self.p/"bundle";self.root.mkdir()
        self.a=self.p/"a.png";self.b=self.p/"b.png";self.out=self.p/"out.webp"
        Image.new("RGB",(32,24),(100,40,20)).save(self.a);Image.new("RGB",(32,24),(20,40,100)).save(self.b)
    def bundle(self,kind):
        name="realesrgan-ncnn-vulkan" if kind=="realesrgan" else "rife-ncnn-vulkan"
        model="realesr-animevideov3" if kind=="realesrgan" else "rife-v4.6"
        folder=self.root/model;folder.mkdir()
        for rel,data in ((name,b"mock"),(model+"/a.param",b"fixture"),(model+"/a.bin",b"fixture"),("LICENSE.txt",b"test only")):
            (self.root/rel).write_bytes(data)
        self.manifest=self.p/"manifest.json"
        self.doc={"kind":kind,"source":SOURCES[kind],"sourceCommit":"a"*40,"licenseReviewed":True,"license":"test","modelLicense":"test","licenseFile":"LICENSE.txt","modelLicenseFile":"LICENSE.txt","executable":name,"model":model,"modelDir":model,"files":{f.relative_to(self.root).as_posix():digest(f) for f in self.root.rglob("*") if f.is_file()}}
        self.manifest.write_text(json.dumps(self.doc))
    def fake(self,cmd,cwd,log,timeout,cpu_only=False):
        dest=Path(cmd[cmd.index("-o")+1])
        size=(64,48) if "-n" in cmd else (32,24)
        Image.new("RGB",size,(50,60,70)).save(dest)
        return subprocess.CompletedProcess(cmd,0,"","")
    def test_upscale_contract(self):
        self.bundle("realesrgan")
        with patch.dict("os.environ",{"OPSIS_CPU_ONLY":"0"}), patch("ncnn_backend.bounded",side_effect=self.fake) as run:
            r=enhance("realesrgan",self.root,self.manifest,self.a,self.out,gpu=0)
        self.assertEqual((r["width"],r["height"]),(64,48));self.assertFalse(r["nativeFrame"]);self.assertFalse(r["approved"])
        self.assertIn("64",run.call_args.args[0]);self.assertEqual(digest(self.out),r["outputSHA256"])
    def test_midpoint_contract(self):
        self.bundle("rife")
        with patch("ncnn_backend.bounded",side_effect=self.fake) as run:
            r=enhance("rife",self.root,self.manifest,self.a,self.out,self.b,gpu=-1)
        self.assertTrue(r["interpolated"]);self.assertEqual(len(r["inputSHA256"]),2);self.assertTrue(run.call_args.kwargs["cpu_only"])
    def test_tamper(self):
        self.bundle("rife");(self.root/"LICENSE.txt").write_text("changed")
        with self.assertRaisesRegex(ValueError,"digest"):verify_bundle(self.root,self.manifest,"rife")
    def test_license_required(self):
        self.bundle("rife");self.doc["licenseReviewed"]=False;self.manifest.write_text(json.dumps(self.doc))
        with self.assertRaisesRegex(ValueError,"license"):verify_bundle(self.root,self.manifest,"rife")
    def test_no_overwrite(self):
        self.bundle("rife");self.out.write_bytes(b"old")
        with self.assertRaises(FileExistsError):enhance("rife",self.root,self.manifest,self.a,self.out,self.b,gpu=-1)
        self.assertEqual(self.out.read_bytes(),b"old")
    def test_invalid_result(self):
        self.bundle("rife")
        with patch("ncnn_backend.bounded",return_value=subprocess.CompletedProcess([],0,"","")):
            with self.assertRaisesRegex(ValueError,"inference output"):enhance("rife",self.root,self.manifest,self.a,self.out,self.b,gpu=-1)
        self.assertFalse(self.out.exists());self.assertFalse(self.out.with_suffix(".json").exists())
    def test_gpu_blocked_in_cpu_mode(self):
        self.bundle("realesrgan")
        with patch.dict("os.environ",{"OPSIS_CPU_ONLY":"1"}):
            with self.assertRaisesRegex(RuntimeError,"forbidden"):enhance("realesrgan",self.root,self.manifest,self.a,self.out,gpu=0)
    def test_device_explicit(self):
        self.bundle("rife")
        with self.assertRaises(ValueError):enhance("rife",self.root,self.manifest,self.a,self.out,self.b)
    def test_input_size_mismatch(self):
        self.bundle("rife");Image.new("RGB",(16,24)).save(self.b)
        with self.assertRaisesRegex(ValueError,"size mismatch"):enhance("rife",self.root,self.manifest,self.a,self.out,self.b,gpu=-1)
