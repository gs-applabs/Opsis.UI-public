import json, tempfile, unittest, shutil
from pathlib import Path
from unittest.mock import patch
import offline_ai as a

class OfflineAITest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/"model";self.root.mkdir()
        (self.root/"model_index.json").write_text('{"_class_name":"LTXPipeline","transformer":["diffusers","LTXVideoTransformer3DModel"]}')
        (self.root/"model.safetensors").write_bytes(b"fixture only, not a model")
        (self.root/"LICENSE.txt").write_text("test-only license")
        self.manifest=Path(self.temp.name)/"manifest.json"
        self.doc={"pipeline":"LTXImageToVideoPipeline","source":"https://example.invalid/model","sourceCommit":"a"*40,"license":"test-only","licenseReviewed":True,"licenseFile":"LICENSE.txt","files":{p.name:a.digest(p) for p in self.root.iterdir()}}
        self.save()
    def save(self):self.manifest.write_text(json.dumps(self.doc))
    def verify(self):return a.verify_model(self.root,self.manifest)
    def test_inventory(self):self.assertEqual(self.verify()["sourceCommit"],"a"*40)
    def test_changed_weight(self):
        (self.root/"model.safetensors").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"digest"):self.verify()
    def test_untracked(self):
        (self.root/"extra.json").write_text("{}")
        with self.assertRaisesRegex(ValueError,"inventory"):self.verify()
    def test_license(self):
        self.doc["licenseReviewed"]=False;self.save()
        with self.assertRaisesRegex(ValueError,"review"):self.verify()
    def test_revision(self):
        self.doc["sourceCommit"]="main";self.save()
        with self.assertRaisesRegex(ValueError,"pinned"):self.verify()
    def test_unsafe_format(self):
        p=self.root/"bad.bin";p.write_bytes(b"fixture");self.doc["files"][p.name]=a.digest(p);self.save()
        with self.assertRaisesRegex(ValueError,"unsafe"):self.verify()
    def test_custom_component(self):
        p=self.root/"model_index.json";p.write_text('{"_class_name":"LTXPipeline","transformer":["custom","Custom"]}')
        self.doc["files"][p.name]=a.digest(p);self.save()
        with self.assertRaisesRegex(ValueError,"component"):self.verify()
    def test_spec(self):a.validate_spec(704,512,97,24,30)
    def test_bad_spec(self):
        for spec in [(701,512,97,24,30),(704,512,96,24,30),(704,512,97,0,30)]:
            with self.assertRaises(ValueError):a.validate_spec(*spec)
    def test_no_runtime(self):
        with patch.object(a,"capabilities",return_value={"runtimeReady":False}):
            with self.assertRaisesRegex(RuntimeError,"unavailable"):a.generate(self.root,self.manifest,"no-image","motion","out.webm")
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg absent")
    def test_real_native_encode(self):
        from PIL import Image
        frames=[Image.new("RGB",(64,64),(i*20,20,100)) for i in range(9)]
        p=Path(self.temp.name)/"draft.webm"
        report=a.encode_draft(frames,p,64,64,24)
        self.assertEqual(report["decodedFrames"],9)
        self.assertEqual(report["nativeFps"],24)
        self.assertFalse(report["approved"])
        self.assertFalse(report["installerEligible"])
        with self.assertRaises(FileExistsError):a.encode_draft(frames,p,64,64,24)
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg absent")
    def test_invalid_frame_cleanup(self):
        from PIL import Image
        p=Path(self.temp.name)/"draft.webm"
        with self.assertRaises(ValueError):a.encode_draft([Image.new("RGB",(32,32))],p,64,64,24)
        self.assertFalse(p.exists())
        self.assertFalse(p.with_name("draft.partial.webm").exists())
