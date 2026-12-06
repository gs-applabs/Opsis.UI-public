"""R124 offline diffusion contract tests (no weights, no real inference)."""
import hashlib, json, os, subprocess, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw
import sd_cpp_backend as sd

class R124(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name);self.root=self.base/"bundle";self.root.mkdir()
        for name,value in (("sd-cli",b"fixture"),("model.safetensors",b"fixture weights"),
                           ("LICENSE",b"MIT test fixture"),("MODEL-LICENSE",b"test fixture")):
            (self.root/name).write_bytes(value)
        self.manifest=self.base/"manifest.json"
        self.doc={"source":sd.SOURCE,"sourceCommit":"a"*40,"modelSource":"https://example.invalid/model",
                  "modelRevision":"b"*40,"codeLicense":"MIT","modelLicense":"fixture",
                  "licenseReviewed":True,"executable":"sd-cli","model":"model.safetensors",
                  "codeLicenseFile":"LICENSE","modelLicenseFile":"MODEL-LICENSE",
                  "files":{p.name:sd.digest(p) for p in self.root.iterdir()}}
        self.pin()
        self.out=self.base/"test.webp"
    def pin(self):
        self.manifest.write_text(json.dumps(self.doc),encoding="utf-8")
        self.sha=sd.digest(self.manifest)
    def call(self,**kwargs):
        return sd.generate(self.root,self.manifest,self.sha,self.out,"Mountain lake at sunrise",
                           **({"width":256,"height":256,"backend":"cpu"}|kwargs))
    def fake(self,cmd,cwd,log,timeout,cpu_only=False):
        self.assertIn("--autodl",cmd)
        self.assertEqual(cmd[cmd.index("--autodl")+1],"off")
        self.assertEqual(cmd[cmd.index("--backend")+1],"cpu")
        self.assertTrue(cpu_only)
        im=Image.new("RGB",(256,256),(30,40,50))
        ImageDraw.Draw(im).rectangle((32,32,128,128),fill=(160,170,180))
        im.save(cmd[cmd.index("-o")+1])
        return subprocess.CompletedProcess(cmd,0,"","")
    def test_pinned_bundle(self):
        d,exe,model=sd.verify(self.root,self.manifest,self.sha)
        self.assertEqual(exe.name,"sd-cli")
        self.assertEqual(model.name,"model.safetensors")
    def test_bad_manifest_digest(self):
        with self.assertRaises(ValueError):sd.verify(self.root,self.manifest,"0"*64)
    def test_modified_model(self):
        (self.root/"model.safetensors").write_bytes(b"tamper")
        with self.assertRaises(ValueError):sd.verify(self.root,self.manifest,self.sha)
    def test_extra_file(self):
        (self.root/"extra.dll").write_bytes(b"tamper")
        with self.assertRaises(ValueError):sd.verify(self.root,self.manifest,self.sha)
    def test_unreviewed_model(self):
        self.doc["licenseReviewed"]=False;self.pin()
        with self.assertRaises(ValueError):sd.verify(self.root,self.manifest,self.sha)
    def test_cpu_only_blocks_vulkan(self):
        with patch.dict(os.environ,{"OPSIS_CPU_ONLY":"1"}):
            with self.assertRaises(RuntimeError):self.call(backend="vulkan0")
    def test_bad_dimensions(self):
        with self.assertRaises(ValueError):self.call(width=257)
    def test_unknown_ram(self):
        with patch.object(sd,"available_ram",return_value=None),patch.object(sd,"bounded") as run:
            with self.assertRaises(RuntimeError):self.call()
            run.assert_not_called()
    def test_existing_output(self):
        self.out.write_bytes(b"old")
        with self.assertRaises(FileExistsError):self.call()
        self.assertEqual(self.out.read_bytes(),b"old")
    def test_valid_draft(self):
        with patch.object(sd,"available_ram",return_value=8*sd.GIB),patch.object(sd,"bounded",side_effect=self.fake):
            r=self.call()
        self.assertEqual(r["outputSHA256"],sd.digest(self.out))
        self.assertFalse(r["approved"]);self.assertFalse(r["hardwareCertified"])
        self.assertEqual(json.loads(self.out.with_suffix(".json").read_text()),r)
        with Image.open(self.out) as im:self.assertEqual(im.size,(256,256))
    def test_uniform_output_rejected(self):
        def fake(cmd,*args,**kwargs):
            Image.new("RGB",(256,256),"white").save(cmd[cmd.index("-o")+1])
            return subprocess.CompletedProcess(cmd,0,"","")
        with patch.object(sd,"available_ram",return_value=8*sd.GIB),patch.object(sd,"bounded",side_effect=fake):
            with self.assertRaises(ValueError):self.call()
        self.assertFalse(self.out.exists());self.assertFalse(self.out.with_suffix(".json").exists())
    def test_subprocess_failure(self):
        with patch.object(sd,"available_ram",return_value=8*sd.GIB),patch.object(sd,"bounded",return_value=subprocess.CompletedProcess([],1,"fail","")):
            with self.assertRaises(RuntimeError):self.call()
        self.assertFalse(self.out.exists())

if __name__=="__main__":unittest.main()
