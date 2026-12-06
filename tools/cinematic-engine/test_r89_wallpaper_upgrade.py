import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from wallpaper_upgrade import fingerprint,prepare,select
from playback_variant import digest


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        self.source=self.root/'old.webm';self.source.write_bytes(b'old')
        self.master=self.root/'new.webm';self.master.write_bytes(b'new')
        self.queue=self.root/'queue.json';self.sha=digest(self.master)
        self.queue.write_text(json.dumps({'scenes':[{'id':'new-scene','state':'approved-test','finalApproved':True,'validation':{'sha256':self.sha}}]}))
        self.ap={'sceneId':'new-scene','approved':True,'mediaSHA256':self.sha}
        self.review={'collection':'standard','kind':'video','action':'remaster','wallpaperId':'old-id','sceneId':'new-scene','sourceFingerprint':fingerprint(self.source),'masterSHA256':self.sha,'approvedForPreparation':True,'rightsReviewed':True,'rightsEvidence':'test fixture only'}
        self.out=self.root/'bundle'
    def prep(self,**kw):return prepare(self.source,self.review,self.queue,self.ap,self.master,self.out,**kw)
    def test_original(self):
        self.assertEqual(select(self.source,self.review,choice='original')['uri'],self.source.as_uri())
    def test_original_changed(self):
        self.source.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'original changed'):self.prep()
    def test_missing_rights(self):
        self.review['rightsReviewed']=False
        with self.assertRaisesRegex(ValueError,'rights review'):self.prep()
    def test_no_overwrite(self):
        self.out.mkdir()
        with self.assertRaises(FileExistsError):self.prep()
    def test_no_implicit_interactive_replacement(self):
        self.source=self.root/'old-page';self.source.mkdir();(self.source/'index.html').write_text('<canvas></canvas>')
        self.review.update(kind='page',collection='add-on',sourceFingerprint=fingerprint(self.source))
        with self.assertRaisesRegex(ValueError,'interactive replacement'):self.prep()
    def test_optimization_not_replacement(self):
        self.review['action']='optimize'
        with self.assertRaisesRegex(ValueError,'same original'):self.prep()
    def test_revoked_candidate(self):
        self.ap['approved']=False
        with self.assertRaises(ValueError):self.prep()
    def test_wrong_candidate_hash(self):
        self.review['masterSHA256']='0'*64
        with self.assertRaisesRegex(ValueError,'review digest'):self.prep()
    def test_duplicate_profile(self):
        with self.assertRaisesRegex(ValueError,'derivative profiles'):self.prep(profiles=[(1280,720,30)]*2)
    def test_invalid_profile(self):
        with self.assertRaisesRegex(ValueError,'derivative profiles'):self.prep(profiles=[(3840,2160,60)])
    def test_link(self):
        p=self.root/'link'
        try:p.symlink_to(self.source)
        except OSError:self.skipTest('symlink unavailable')
        with self.assertRaises(ValueError):fingerprint(p)
    def test_original_survives_candidate_tamper(self):
        self.out.mkdir();(self.out/'upgrade.json').write_text('{}')
        pin=fingerprint(self.out);(self.out/'upgrade.json').write_text('tampered')
        with self.assertRaisesRegex(ValueError,'bundle digest'):select(self.source,self.review,choice='enhanced',bundle=self.out,bundle_fingerprint=pin)
        self.assertEqual(select(self.source,self.review,choice='original')['uri'],self.source.as_uri())
    def test_builtin_original_identity(self):
        self.review['kind']='builtin';r=select(self.source,self.review,choice='original')
        self.assertIsNone(r['uri']);self.assertEqual(r['wallpaperId'],'old-id')
    def test_non_original_mode_blocked(self):
        with self.assertRaisesRegex(ValueError,'explicit choice'):select(self.source,self.review,choice='auto')

if __name__=='__main__':unittest.main(verbosity=2)
