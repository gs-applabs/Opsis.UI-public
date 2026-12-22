import json, tempfile, struct, unittest, shutil, subprocess
from pathlib import Path
from unittest.mock import patch
import release_gate as g
import model_manifest as m
from offline_ai import digest

class R12Test(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name);self.media=self.root/"approved.webm";self.media.write_bytes(b"fixture")
        self.sha=digest(self.media);self.queue=self.root/"queue.json"
        self.scene={"id":"scene","state":"approved-review","finalApproved":True,"validation":{"sha256":self.sha}}
        self.approval={"sceneId":"scene","approved":True,"mediaSHA256":self.sha}
        self.save()
    def save(self):self.queue.write_text(json.dumps({"scenes":[self.scene]}))
    def gate(self):return g.certify(self.queue,"scene",self.media,self.approval)
    def temporal(self, **overrides):
        report={"technicalVerdict":"PASS","failures":[],"metrics":{"uniqueSeconds":30},"mediaSHA256":self.sha}
        report.update(overrides)
        return report
    def test_pinned(self):
        with patch.object(g,"stream_profile",return_value=(1920,1080,60,30)),patch.object(g,"technical_report",return_value={"sha256":self.sha}),patch("production_temporal.analyze",return_value=self.temporal()) as verify:
            r=self.gate();self.assertTrue(r["technicalPass"]);self.assertFalse(r["nativeInstallerCertified"])
            self.assertEqual(r["temporalScreening"]["mediaSHA256"],self.sha)
            verify.assert_called_once_with(self.media,1920,1080,60,30)
    def test_temporal_repetition_blocks_release(self):
        with patch.object(g,"stream_profile",return_value=(1920,1080,60,30)),patch.object(g,"technical_report",return_value={"sha256":self.sha}),patch("production_temporal.analyze",return_value=self.temporal(technicalVerdict="FAIL",failures=["REPEATED_SEGMENT"])):
            with self.assertRaisesRegex(ValueError,"REPEATED_SEGMENT"):self.gate()
    def test_temporal_digest_mismatch_blocks_release(self):
        with patch.object(g,"stream_profile",return_value=(1920,1080,60,30)),patch.object(g,"technical_report",return_value={"sha256":self.sha}),patch("production_temporal.analyze",return_value=self.temporal(mediaSHA256="0"*64)):
            with self.assertRaisesRegex(ValueError,"changed"):self.gate()
    def test_queue_revoked_during_decode(self):
        def revoke(*args):
            self.scene["finalApproved"]=False;self.save()
            return self.temporal()
        with patch.object(g,"stream_profile",return_value=(1920,1080,60,30)),patch.object(g,"technical_report",return_value={"sha256":self.sha}),patch("production_temporal.analyze",side_effect=revoke):
            with self.assertRaisesRegex(ValueError,"not approved"):self.gate()
    def test_bytes_changed_during_decode(self):
        def replace(*args):
            self.media.write_bytes(b"changed")
            return self.temporal()
        with patch.object(g,"stream_profile",return_value=(1920,1080,60,30)),patch.object(g,"technical_report",return_value={"sha256":self.sha}),patch("production_temporal.analyze",side_effect=replace):
            with self.assertRaisesRegex(ValueError,"digest mismatch"):self.gate()
    def test_replacement_approval(self):
        self.media.write_bytes(b"replacement");self.approval["mediaSHA256"]=digest(self.media)
        with self.assertRaisesRegex(ValueError,"canonical"):self.gate()
    def test_excluded(self):
        self.scene["excludedFromInstaller"]=True;self.save()
        with self.assertRaisesRegex(ValueError,"blocked"):self.gate()
    def test_hold(self):
        self.scene["excludedFromProductionUntilReview"]=True;self.save()
        with self.assertRaisesRegex(ValueError,"blocked"):self.gate()
    def test_missing_current_digest(self):
        self.scene["historicalValidation"]=self.scene.pop("validation");self.save()
        with self.assertRaisesRegex(ValueError,"canonical"):self.gate()
    def test_changed_during_check(self):
        with patch.object(g,"stream_profile",return_value=(1920,1080,60,30)),patch.object(g,"technical_report",return_value={"sha256":"0"*64}):
            with self.assertRaisesRegex(ValueError,"changed"):self.gate()
    def test_report_no_overwrite(self):
        p=self.root/"report.json";g.write_new_json(p,{"a":1})
        with self.assertRaises(FileExistsError):g.write_new_json(p,{"a":2})
        self.assertEqual(json.loads(p.read_text()),{"a":1})
    def probe(self,**changes):
        s={"codec_type":"video","codec_name":"vp9","width":1920,"height":1080,"pix_fmt":"yuv420p","r_frame_rate":"60/1","avg_frame_rate":"60/1"};s.update(changes)
        return {"streams":[s],"format":{"format_name":"matroska,webm","duration":"29.999"}}
    def test_profile(self):
        with patch.object(g.subprocess,"check_output",return_value=json.dumps(self.probe()).encode()):
            self.assertEqual(g.stream_profile(self.media),(1920,1080,60,30))
    def test_bad_profile(self):
        for changes in ({"width":1280},{"avg_frame_rate":"30/1"},{"codec_name":"h264"},{"pix_fmt":"yuv444p"}):
            with patch.object(g.subprocess,"check_output",return_value=json.dumps(self.probe(**changes)).encode()):
                with self.assertRaises(ValueError):g.stream_profile(self.media)
    def test_audio_rejected(self):
        d=self.probe();d["streams"].append({"codec_type":"audio"})
        with patch.object(g.subprocess,"check_output",return_value=json.dumps(d).encode()):
            with self.assertRaisesRegex(ValueError,"one video"):g.stream_profile(self.media)
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg absent")
    def test_actual_short_clip_rejected(self):
        p=self.root/"short.webm"
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=size=64x64:rate=60:duration=1","-c:v","libvpx-vp9","-pix_fmt","yuv420p",str(p)],check=True)
        with self.assertRaisesRegex(ValueError,"resolution"):g.stream_profile(p)
    def model(self):
        r=self.root/"model";r.mkdir()
        (r/"model_index.json").write_text('{"_class_name":"LTXPipeline"}')
        (r/"LICENSE.txt").write_text("fixture license")
        header=json.dumps({"weight":{"dtype":"F32","shape":[1],"data_offsets":[0,4]}}).encode()
        (r/"model.safetensors").write_bytes(struct.pack("<Q",len(header))+header+b"\0"*4)
        return r
    def prep(self,r):return m.prepare(r,"https://example.invalid/model","a"*40,"fixture","LICENSE.txt")
    def test_manifest_no_auto_review(self):
        r=self.model();d=self.prep(r)
        self.assertFalse(d["licenseReviewed"]);self.assertEqual(d["structuralTensorChecks"]["model.safetensors"]["tensorCount"],1)
        p=self.root/"manifest.json";g.write_new_json(p,d)
        with self.assertRaisesRegex(ValueError,"review"):m.verify_prepared(r,p)
        d["licenseReviewed"]=True;p.write_text(json.dumps(d))
        self.assertEqual(m.verify_prepared(r,p)["sourceCommit"],"a"*40)
    def test_bad_header(self):
        r=self.model();(r/"model.safetensors").write_bytes(b"fake")
        with self.assertRaisesRegex(ValueError,"truncated"):self.prep(r)
    def test_unsafe_file(self):
        r=self.model();(r/"payload.py").write_text("pass")
        with self.assertRaisesRegex(ValueError,"unsupported"):self.prep(r)
    def test_invalid_offsets(self):
        r=self.model();h=json.dumps({"x":{"dtype":"F32","shape":[1],"data_offsets":[0,8]}}).encode()
        (r/"model.safetensors").write_bytes(struct.pack("<Q",len(h))+h+b"\0"*4)
        with self.assertRaisesRegex(ValueError,"outside"):self.prep(r)

    def test_verify_cli_rejects_hash_pinned_invalid_tensor(self):
        r=self.model();d=self.prep(r);d["licenseReviewed"]=True
        p=self.root/"manifest.json"
        invalid=r/"model.safetensors";invalid.write_bytes(b"fixture only")
        d["files"]["model.safetensors"]=digest(invalid)
        p.write_text(json.dumps(d))
        import sys
        result=subprocess.run([sys.executable,str(Path(m.__file__).with_name("offline_ai.py")),"verify","--model",str(r),"--manifest",str(p)],capture_output=True,text=True,timeout=30)
        self.assertNotEqual(result.returncode,0)
        self.assertNotIn('"verified": true',result.stdout)

    def test_verify_cli_accepts_structural_fixture_without_inference_claim(self):
        r=self.model();d=self.prep(r);d["licenseReviewed"]=True
        p=self.root/"manifest.json";p.write_text(json.dumps(d))
        import sys
        result=subprocess.run([sys.executable,str(Path(m.__file__).with_name("offline_ai.py")),"verify","--model",str(r),"--manifest",str(p)],capture_output=True,text=True,timeout=30,check=True)
        report=json.loads(result.stdout)
        self.assertTrue(report["verified"])
        self.assertTrue(report["structuralChecksPassed"])
        self.assertFalse(report["inferenceCertified"])
