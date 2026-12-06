import unittest,tempfile,json,hashlib,subprocess,sys
from pathlib import Path
from PIL import Image
from review_stage import init,prepare,recover,paths

class R31Stage(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.p=Path(self.temp.name)
        self.root=init(self.p/"sandbox");self.media=self.p/"fixture.webm";self.media.write_bytes(b"fixture")
        self.poster=self.p/"poster.webp";Image.new("RGB",(32,24),(12,34,56)).save(self.poster,"WEBP")
        self.scene="r31-fixture";sha=hashlib.sha256(self.media.read_bytes()).hexdigest();self.queue=self.p/"queue.json"
        self.queue.write_text(json.dumps({"scenes":[{"id":self.scene,"state":"approved-test","finalApproved":True,"validation":{"sha256":sha}}]}))
        self.approval={"sceneId":self.scene,"approved":True,"mediaSHA256":sha}
    def prep(self):prepare(self.root,self.queue,self.scene,self.media,self.approval,self.poster)
    def finish(self):return recover(self.root,self.queue,self.scene,self.approval)
    def test_prepare_and_recover(self):
        self.prep();dest,tx=paths(self.root,self.scene);self.assertFalse(dest.exists());self.assertFalse(self.finish());self.assertTrue(self.finish())
    def test_tamper(self):
        self.prep();dest,tx=paths(self.root,self.scene);(tx/"payload/wallpaper.webm").write_bytes(b"changed")
        with self.assertRaises(ValueError):self.finish()
        self.assertFalse(dest.exists())
    def test_existing(self):
        self.prep();dest,tx=paths(self.root,self.scene);dest.mkdir();(dest/"keep").write_text("keep")
        with self.assertRaises(FileExistsError):self.finish()
        self.assertEqual((dest/"keep").read_text(),"keep")
    def test_incomplete(self):
        self.prep();dest,tx=paths(self.root,self.scene);(tx/"receipt.json").unlink()
        with self.assertRaisesRegex(ValueError,"incomplete"):self.finish()
    def test_live_host(self):
        (self.root/"Opsis.exe").write_bytes(b"fixture")
        with self.assertRaises(ValueError):self.prep()
    def test_revoked(self):
        self.prep();self.approval["approved"]=False
        with self.assertRaises(ValueError):self.finish()
    def test_process_exit(self):
        ap=self.p/"approval.json";ap.write_text(json.dumps(self.approval))
        cmd=[sys.executable,"-c","import json,os,sys;from review_stage import prepare;prepare(sys.argv[1],sys.argv[2],sys.argv[3],sys.argv[4],json.load(open(sys.argv[5])),sys.argv[6]);os._exit(77)",str(self.root),str(self.queue),self.scene,str(self.media),str(ap),str(self.poster)]
        self.assertEqual(subprocess.run(cmd,cwd=Path(__file__).parent,timeout=30).returncode,77);self.assertFalse(self.finish())
