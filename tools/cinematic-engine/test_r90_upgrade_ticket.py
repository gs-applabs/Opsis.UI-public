import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from upgrade_ticket import export_trial
from wallpaper_upgrade import fingerprint
from playback_variant import digest

class TicketTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        self.source=self.root/'old.webm';self.source.write_bytes(b'original');self.bundle=self.root/'bundle';self.bundle.mkdir();self.candidate=self.bundle/'candidate.webm';self.candidate.write_bytes(b'candidate')
        self.output=self.root/'x-TRIAL.json'
        self.review={'collection':'standard','kind':'video','wallpaperId':'old','sourceFingerprint':fingerprint(self.source),'approvedForPreparation':True,'rightsReviewed':True,'rightsEvidence':'fixture'}
        self.selection={'choice':'enhanced','bundle':self.bundle,'bundle_fingerprint':fingerprint(self.bundle)}
        self.result={'playback':{'mode':'video-trial','selectedMedia':{'uri':self.candidate.as_uri(),'sha256':digest(self.candidate)},'candidateProfile':[1280,720,30]}}
        self.mock=patch('upgrade_ticket.select',return_value=self.result);self.mock.start();self.addCleanup(self.mock.stop)
    def run_export(self):return export_trial(self.source,self.review,self.output,**self.selection)
    def test_exact_ticket(self):
        r=self.run_export();self.assertEqual(r,json.loads(self.output.read_text()));self.assertEqual(r['originalPath'],str(self.source));self.assertEqual(r['candidateSHA256'],digest(self.candidate));self.assertFalse(r['productionEligible']);self.assertEqual(r['mode'],'Video')
    def test_no_overwrite(self):
        self.output.write_text('keep')
        with self.assertRaises(FileExistsError):self.run_export()
        self.assertEqual(self.output.read_text(),'keep')
    def test_tamper(self):
        self.candidate.write_bytes(b'changed')
        with self.assertRaises(ValueError):self.run_export()
        self.assertFalse(self.output.exists())
    def test_outside_bundle(self):
        self.result['playback']['selectedMedia']={'uri':self.source.as_uri(),'sha256':digest(self.source)}
        with self.assertRaises(ValueError):self.run_export()
    def test_no_static_ticket(self):
        self.result['playback']['mode']='static';self.result['playback']['selectedMedia']=None
        with self.assertRaises(ValueError):self.run_export()
    def test_no_original_ticket(self):
        self.selection['choice']='original'
        with self.assertRaises(ValueError):self.run_export()
    def test_page_identity(self):
        self.source=self.root/'page';self.source.mkdir();(self.source/'index.html').write_text('<canvas></canvas>');self.review.update(kind='page',collection='add-on',sourceFingerprint=fingerprint(self.source))
        r=self.run_export();self.assertEqual(r['originalPath'],str(self.source/'index.html'));self.assertEqual(r['mode'],'Page')
    def test_builtin_blocked(self):
        self.review['kind']='builtin'
        with self.assertRaises(ValueError):self.run_export()
    def test_output_inside_bundle(self):
        self.output=self.bundle/'x-TRIAL.json'
        with self.assertRaises(ValueError):self.run_export()
    def test_bundle_drift(self):
        (self.bundle/'extra.txt').write_text('unexpected')
        with self.assertRaisesRegex(ValueError,'bundle changed'):self.run_export()

if __name__=='__main__':unittest.main(verbosity=2)
