import hashlib,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from ai_input_snapshot import snapshot

class SnapshotTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.p=Path(t.name)/'source.png'
        Image.new('RGB',(16,12),(1,2,3)).save(self.p)
    def test_digest_and_pixels_from_same_bytes(self):
        old=self.p.read_bytes();im,d=snapshot(self.p)
        Image.new('RGB',(16,12),'red').save(self.p)
        self.assertEqual(d,hashlib.sha256(old).hexdigest());self.assertEqual(im.getpixel((0,0)),(1,2,3))
        self.assertNotEqual(d,hashlib.sha256(self.p.read_bytes()).hexdigest())
    def test_animated_rejected(self):
        p=self.p.with_suffix('.webp');Image.new('RGB',(16,12),'red').save(p,save_all=True,append_images=[Image.new('RGB',(16,12),'blue')],duration=100)
        with self.assertRaisesRegex(ValueError,'static'):snapshot(p)
    def test_byte_budget(self):
        with patch('ai_input_snapshot.MAX_BYTES',1):
            with self.assertRaisesRegex(ValueError,'byte budget'):snapshot(self.p)
    def test_dimensions(self):
        Image.new('RGB',(3841,1)).save(self.p)
        with self.assertRaisesRegex(ValueError,'image budget'):snapshot(self.p)
    def test_missing(self):
        with self.assertRaises(ValueError):snapshot(self.p.with_suffix('.missing'))
if __name__=='__main__':unittest.main()
