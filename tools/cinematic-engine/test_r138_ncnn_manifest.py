import tempfile,unittest,json
from pathlib import Path
from ncnn_manifest import prepare
from ncnn_backend import verify_bundle

class NCNNManifestTests(unittest.TestCase):
    def make(self,root):
        root.mkdir()
        (root/'rife-ncnn-vulkan').write_bytes(b'fixture only')
        (root/'rife-v4.6').mkdir()
        (root/'rife-v4.6'/'fixture.param').write_text('fixture only')
        (root/'rife-v4.6'/'fixture.bin').write_bytes(b'fixture only')
        (root/'CODE-LICENSE.txt').write_text('test fixture code license')
        (root/'MODEL-LICENSE.txt').write_text('test fixture model license')
    def draft(self,root,**kw):
        args=dict(kind='rife',revision='a'*40,executable='rife-ncnn-vulkan',model='rife-v4.6',
                  model_dir='rife-v4.6',license_id='fixture-code',license_file='CODE-LICENSE.txt',
                  model_license='fixture-model',model_license_file='MODEL-LICENSE.txt')
        args.update(kw)
        return prepare(root,**args)
    def test_draft_never_approved(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'bundle';self.make(root);doc=self.draft(root)
            self.assertEqual(doc['fileCount'],5)
            self.assertFalse(doc['licenseReviewed'])
            self.assertFalse(doc['approved'])
            self.assertFalse(doc['actualInference'])
            m=Path(d)/'manifest.json';m.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError,'license review'):verify_bundle(root,m,'rife')
    def test_bad_metadata(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'bundle';self.make(root)
            for kw in ({'revision':'main'},{'model_dir':'../escape'},{'model_license':''},
                       {'archive_sha256':'invalid'},{'executable':'CODE-LICENSE.txt'}):
                with self.assertRaises(ValueError):self.draft(root,**kw)
    def test_missing_weights(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'bundle';self.make(root);(root/'rife-v4.6'/'fixture.bin').unlink()
            with self.assertRaises(ValueError):self.draft(root)

if __name__=='__main__':unittest.main()
