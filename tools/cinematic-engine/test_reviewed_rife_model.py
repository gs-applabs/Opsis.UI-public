import hashlib
import json
import unittest
from pathlib import Path
from reviewed_rife_model import MANIFEST,check_bytes,graph

class ReviewedRifeModelTests(unittest.TestCase):
    def test_exact_pins(self):
        d=json.loads(MANIFEST.read_text(encoding='utf-8'))
        self.assertEqual(d['model'],'rife-v4.6')
        self.assertEqual(len(d['files']),6)
        self.assertEqual(sum(f['bytes'] for f in d['files'] if f['name'].startswith('flownet.')),10630852)
        self.assertEqual(d['modelLicense'],'MIT')
        self.assertFalse(d['actualInference']);self.assertFalse(d['approved'])
        self.assertFalse(d['installerEligible'])
    def test_reject_modified_bytes(self):
        data=b'fixture'
        item={'bytes':len(data),'name':'test','gitBlob':hashlib.sha1(b'blob 7\0'+data).hexdigest(),
              'sha256':hashlib.sha256(data).hexdigest()}
        self.assertEqual(check_bytes(data,item),item['sha256'])
        for bad in (b'changed',b'wrong size'):
            with self.assertRaises(ValueError):check_bytes(bad,item)
    def test_graph_invalid(self):
        for data in (b'',b'7767517\n1 2\n',b'7767517\n215 276\n'):
            with self.assertRaises(ValueError):graph(data)

if __name__=='__main__':unittest.main()
