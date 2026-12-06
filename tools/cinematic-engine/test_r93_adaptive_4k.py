"""Exercise verified-profile selection rather than trusting package metadata."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from reviewed_playback import plan
from playback_variant import digest
from wallpaper_upgrade import fingerprint, select
from review_migration import PAGE, inventory

UHD=(3840,2160,60)
FHD=(1920,1080,60)
HD=(1280,720,30)

class Adaptive4KTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        self.master=self.root/'master.webm';self.master.write_bytes(b'master-fixture')
        self.sha=digest(self.master);self.scene='fixture';self.queue=self.root/'queue.json'
        self.queue.write_text(json.dumps({'scenes':[{'id':self.scene,'state':'approved-test','finalApproved':True,'validation':{'sha256':self.sha}}]}))
        self.ap={'sceneId':self.scene,'approved':True,'mediaSHA256':self.sha};self.profile=UHD
        self.probe=patch('reviewed_playback.probe',side_effect=self.metadata);self.probe.start();self.addCleanup(self.probe.stop)
        self.validate=patch('reviewed_playback.validate',return_value={});self.validate.start();self.addCleanup(self.validate.stop)
    def metadata(self,path,ffprobe):
        p=HD if Path(path).name=='hd.webm' else self.profile
        return {'streams':[{'width':p[0],'height':p[1]}],'format':{'duration':'30'}}
    def choose(self,measurements=None,ram=4*1024**3,cpus=4,**kw):
        return plan(self.queue,self.scene,self.master,self.ap,kw.pop('variants',[]),measurements if measurements is not None else {UHD:75},ram,cpus,**kw)
    def test_explicit_4k(self):
        r=self.choose(prefer_4k=True);self.assertEqual(r['candidateProfile'],list(UHD));self.assertEqual(r['canonicalProfile'],list(UHD));self.assertEqual(r['availableProfiles'],[list(UHD)]);self.assertEqual(r['selectedMedia']['sha256'],self.sha);self.assertFalse(r['productionEligible']);self.assertFalse(r['nativePlaybackCertified'])
    def test_default_no_4k(self):
        self.assertIsNone(self.choose()['candidateProfile'])
    def test_insufficient_decode(self):
        self.assertIsNone(self.choose({UHD:74.99},prefer_4k=True)['candidateProfile'])
    def test_insufficient_ram(self):
        self.assertIsNone(self.choose(ram=4*1024**3-1,prefer_4k=True)['candidateProfile'])
    def test_insufficient_cpu(self):
        self.assertIsNone(self.choose(cpus=3,prefer_4k=True)['candidateProfile'])
    def test_battery_policy(self):
        p=self.root/'hd.webm';p.write_bytes(b'variant');v={'path':p,'review':{'scope':'playback-trial-only','approvedForPlaybackTrial':True,'sceneId':self.scene,'sourceSHA256':self.sha,'profile':list(HD),'mediaSHA256':digest(p)}}
        r=self.choose({UHD:120,HD:60},prefer_4k=True,battery_saver=True,variants=[v]);self.assertEqual(r['candidateProfile'],list(HD));self.assertEqual(r['selectedMedia']['sha256'],digest(p))
    def test_actual_fhd_cannot_be_4k(self):
        self.profile=FHD;r=self.choose({UHD:150,FHD:90},prefer_4k=True);self.assertEqual(r['canonicalProfile'],list(FHD));self.assertEqual(r['candidateProfile'],list(FHD))
    def test_invalid_measurement(self):
        for v in (True,float('nan'),float('inf'),-1,'75'):
            with self.subTest(v=v),self.assertRaises(ValueError):self.choose({UHD:v},prefer_4k=True)
    def test_invalid_opt_in(self):
        with self.assertRaises(ValueError):self.choose(prefer_4k=1)
    def test_receipt_must_match_decoded_master(self):
        self.profile=FHD;src=self.root/'original.webm';src.write_bytes(b'original');bundle=self.root/'bundle';bundle.mkdir();pack=bundle/'enhanced';pack.mkdir();(pack/'wallpaper.webm').write_bytes(self.master.read_bytes());(pack/'poster.webp').write_bytes(b'poster');(pack/'index.html').write_bytes(PAGE);(pack/'opsis-wallpaper.json').write_text(json.dumps({'WallpaperId':'old'}));(bundle/'variants').mkdir()
        review={'collection':'standard','wallpaperId':'old','kind':'video','action':'remaster','sceneId':self.scene,'sourceFingerprint':fingerprint(src),'masterSHA256':self.sha,'approvedForPreparation':True,'rightsReviewed':True,'rightsEvidence':'fixture'}
        receipt={**review,'package':inventory(pack,'old'),'variants':[],'masterProfile':list(UHD)};(bundle/'upgrade.json').write_text(json.dumps(receipt))
        with self.assertRaisesRegex(ValueError,'profile does not match decoded media'):select(src,review,choice='enhanced',bundle=bundle,bundle_fingerprint=fingerprint(bundle),queue=self.queue,approval=self.ap,measurements={UHD:100,FHD:80},ram=4*1024**3,cpus=6,prefer_4k=True)

if __name__=='__main__':unittest.main(verbosity=2)
