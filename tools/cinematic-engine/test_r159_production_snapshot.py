"""Production input admission, not rendering or asset-rights certification."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from production_snapshot import asset_path, open_regular, read_json, referenced_assets, snapshot


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def ref(path, raw=b'fixture'):
    return {'path':path,'sha256':sha(raw),'license':'fixture-only','provenance':'synthetic test'}


class ProductionSnapshotTests(unittest.TestCase):
    def test_windows_aliases_rejected_cross_platform(self):
        for name in ('CON.png','CONIN$.png','COM¹.png','LPT².jpg','NUL .png',
                     'ASSET~1.png','a/../b.png','a//b.png','a\\b.png'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                asset_path(name)
        self.assertEqual(asset_path('approved/plate.png'),'approved/plate.png')

    def test_directory_aliases_and_file_directory_conflicts(self):
        for names in (('Assets/a.png','assets/b.png'),('a.png','a.png/b.jpg'),
                      ('a.png/b.jpg','a.png'),('a.png','A.PNG')):
            with self.subTest(names=names), self.assertRaises(ValueError):
                referenced_assets({'layers':[ref(n) for n in names]})
        self.assertEqual(len(referenced_assets({'layers':[ref('a.png'),ref('a.png')]})),1)

    def test_nonfinite_exponents_and_duplicate_fields_rejected(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/'input.json'
            for raw in ('{"x":1e309}','{"x":-1e309}','{"x":NaN}','{"x":1,"x":2}'):
                p.write_text(raw,encoding='utf-8')
                with self.subTest(raw=raw), self.assertRaises(ValueError):
                    read_json(p)

    def test_opened_input_size_admission_and_change_detection(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/'input.json'
            p.write_bytes(b'{}')
            with open_regular(p,2,2) as (f,size):
                self.assertEqual(size,2)
                self.assertEqual(f.read(),b'{}')
            for limit,expected in ((1,None),(3,3)):
                with self.assertRaises(ValueError):
                    with open_regular(p,limit,expected): pass
            with self.assertRaises(ValueError):
                with open_regular(Path(tmp),100): pass
            # A larger or truncated replacement is refused before copying.
            p.write_bytes(b'{ }')
            with self.assertRaises(ValueError):
                with open_regular(p,10,2): pass

    def test_snapshot_receipt_pins_queue_and_does_not_grant_approval(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp); output=root/'output'; output.mkdir()
            asset=root/'plate.png'; asset.write_bytes(b'fixture')
            recipe=root/'recipe.json'; recipe.write_text(json.dumps({'base':ref('plate.png')}),encoding='utf-8')
            entry=ref('plate.png');entry.pop('path')
            entry.update(rightsReviewed=True,rightsEvidence='synthetic fixture only')
            manifest=root/'manifest.json'
            doc={'schema':1,'sceneId':'cinematic-02','recipeSHA256':sha(recipe.read_bytes()),
                 'assets':{'plate.png':entry}}
            manifest.write_text(json.dumps(doc),encoding='utf-8')
            pin=sha(manifest.read_bytes())
            with snapshot(recipe,manifest,pin,output) as (staged,receipt):
                self.assertEqual((staged.parent/'plate.png').read_bytes(),b'fixture')
                self.assertEqual(receipt['productionQueueSHA256'],sha(Path(__file__).with_name('production-queue.json').read_bytes()))
                self.assertTrue(receipt['sourceSnapshotVerified'])
                self.assertFalse(receipt['approved'])
                self.assertFalse(receipt['installerEligible'])
                self.assertFalse(receipt['productionEligible'])
            self.assertFalse(staged.exists())
            asset.write_bytes(b'changed')
            with self.assertRaises(ValueError):
                with snapshot(recipe,manifest,pin,output): pass
            doc['sceneId']='cinematic-03'
            manifest.write_text(json.dumps(doc),encoding='utf-8')
            with self.assertRaises(ValueError):
                with snapshot(recipe,manifest,sha(manifest.read_bytes()),output): pass


if __name__=='__main__':
    unittest.main()
