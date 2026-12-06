import hashlib,json,tempfile,unittest
from pathlib import Path
from asset_registry import verify_catalog,admit_approved_media,git_blob,safe_path

class RegistryTests(unittest.TestCase):
 def setUp(self):
    self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.p=Path(self.tmp.name)
    self.asset=self.p/'model.glb';self.asset.write_bytes(b'fixture');(self.p/'LICENSE.md').write_text('test license')
    self.catalog=self.p/'catalog.json';self.item={'id':'model','path':'model.glb','gitBlobSHA1':git_blob(self.asset),'sourceCommit':'a'*40,'source':'https://example.org/model','license':'CC0','attribution':'fixture','licenseFile':'LICENSE.md','scope':'test-fixture','installerEligible':False}
    self.queue=self.p/'queue.json';self.queue.write_text(json.dumps({'scenes':[{'id':'approved','state':'approved-r2','finalApproved':True,'validation':{'sha256':hashlib.sha256(b'approved bytes').hexdigest()}},{'id':'rejected','state':'rejected-overlap','finalApproved':False},{'id':'hold','state':'hold-originality-review','finalApproved':False}]}))
    self.video=self.p/'approved.webm';self.video.write_bytes(b'approved bytes');self.approval={'sceneId':'approved','approved':True,'mediaSHA256':hashlib.sha256(self.video.read_bytes()).hexdigest()}
 def check(self,items=None):
    self.catalog.write_text(json.dumps({'assets':[self.item] if items is None else items}));return verify_catalog(self.p,self.catalog)
 def test_valid(self): self.assertEqual(len(self.check()['verifiedAssets']),1)
 def test_tampered(self):
    self.asset.write_bytes(b'changed');self.assertRaises(ValueError,self.check)
 def test_duplicate(self): self.assertRaises(ValueError,self.check,[self.item,self.item])
 def test_traversal(self): self.assertRaises(ValueError,safe_path,self.p,'../model.glb')
 def test_absolute(self): self.assertRaises(ValueError,safe_path,self.p,str(self.asset.resolve()))
 def test_missing_license(self):
    self.item['licenseFile']='not-found';self.assertRaises(ValueError,self.check)
 def test_fixture_not_release(self):
    self.item['installerEligible']=True;self.assertRaises(ValueError,self.check)
 def test_no_provenance(self):
    self.item['sourceCommit']='';self.assertRaises(ValueError,self.check)
 def test_approval(self): self.assertTrue(admit_approved_media(self.queue,'approved',self.video,self.approval)['approvalVerified'])
 def test_rejected(self): self.assertRaises(ValueError,admit_approved_media,self.queue,'rejected',self.video,self.approval)
 def test_hold(self): self.assertRaises(ValueError,admit_approved_media,self.queue,'hold',self.video,self.approval)
 def test_tampered_media(self):
    self.video.write_bytes(b'new');self.assertRaises(ValueError,admit_approved_media,self.queue,'approved',self.video,self.approval)
 def test_wrong_approval(self):
    self.approval['sceneId']='elsewhere';self.assertRaises(ValueError,admit_approved_media,self.queue,'approved',self.video,self.approval)

 def test_replacement_approval(self):
    self.video.write_bytes(b'new');self.approval['mediaSHA256']=hashlib.sha256(self.video.read_bytes()).hexdigest()
    self.assertRaises(ValueError,admit_approved_media,self.queue,'approved',self.video,self.approval)
