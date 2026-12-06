import unittest,tempfile,json,hashlib
from pathlib import Path
from host_playback_contract import playback_intent,validate_sources,load_contract

class R30HostContract(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.p=Path(self.temp.name)
        self.media=self.p/"test clip.webm";self.media.write_bytes(b"synthetic contract fixture, not playable")
        self.sha=hashlib.sha256(self.media.read_bytes()).hexdigest()
        self.queue=self.p/"queue.json";self.scene={"id":"fixture","state":"approved-test","finalApproved":True,"validation":{"sha256":self.sha}}
        self.approval={"sceneId":"fixture","approved":True,"mediaSHA256":self.sha}
        self.queue.write_text(json.dumps({"scenes":[self.scene]}))
    def test_intent_never_writes_settings(self):
        r=playback_intent(self.queue,"fixture",self.media,self.approval)
        self.assertIn("test%20clip.webm",r["localMediaUri"]);self.assertFalse(r["settingsWritten"]);self.assertFalse(r["nativePlaybackCertified"])
    def test_draft_rejected(self):
        self.scene["finalApproved"]=False;self.queue.write_text(json.dumps({"scenes":[self.scene]}))
        with self.assertRaises(ValueError):playback_intent(self.queue,"fixture",self.media,self.approval)
    def test_tamper_rejected(self):
        self.media.write_bytes(b"different")
        with self.assertRaises(ValueError):playback_intent(self.queue,"fixture",self.media,self.approval)
    def test_missing_source_rejected(self):
        with self.assertRaisesRegex(ValueError,"inventory"):validate_sources(load_contract(),{})
    def test_wrong_blob_rejected(self):
        c=load_contract()
        with self.assertRaisesRegex(ValueError,"digest"):validate_sources(c,{x["path"]:b"wrong" for x in c["files"]})
