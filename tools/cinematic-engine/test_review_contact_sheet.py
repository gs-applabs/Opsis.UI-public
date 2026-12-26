"""Exercise actual decoding and the no-approval/no-clobber review contract."""
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from PIL import Image
from review_contact_sheet import build, digest
from temporal_verify import analyze


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg unavailable')
class ShotReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.media = cls.root / 'still.webm'
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                        'color=size=160x90:rate=10:duration=2', '-c:v', 'libvpx-vp9',
                        '-pix_fmt', 'yuv420p', str(cls.media)], check=True, timeout=60)
        cls.report = analyze(cls.media, 160, 90, 10, 2)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def case(self, name, **updates):
        path = self.root / (name + '-report.json')
        path.write_text(json.dumps(dict(self.report, **updates)), encoding='utf-8')
        return path, self.root / (name + '.png')

    def test_failed_clip_can_be_reviewed_without_approval(self):
        report, output = self.case('still')
        self.assertEqual(self.report['technicalVerdict'], 'FAIL')
        doc = build(self.media, report, output)
        self.assertEqual(doc['technicalVerdict'], 'FAIL')
        self.assertFalse(doc['approved'])
        self.assertFalse(doc['installerEligible'])
        self.assertTrue(doc['manualVisualReviewRequired'])
        self.assertEqual(len(doc['samples']), 9)
        self.assertEqual([doc['samples'][i]['frame'] for i in (0, 8)], [0, 19])
        self.assertEqual(doc['sheetSHA256'], digest(output))
        self.assertEqual(doc['temporalReportSHA256'], digest(report))
        self.assertEqual(json.loads(output.with_suffix('.json').read_text(encoding='utf-8')), doc)
        with Image.open(output) as image:
            self.assertEqual(image.size, (1200, 860))
        with self.assertRaises(FileExistsError):
            build(self.media, report, output)

    def test_mismatched_media_digest_rejected(self):
        report, output = self.case('mismatch', mediaSHA256='0'*64)
        with self.assertRaisesRegex(ValueError, 'differs'):
            build(self.media, report, output)
        self.assertFalse(output.exists())
        self.assertFalse(output.with_suffix('.json').exists())

    def test_inconsistent_verdict_rejected(self):
        report, output = self.case('verdict', technicalVerdict='PASS')
        with self.assertRaisesRegex(ValueError, 'verdict'):
            build(self.media, report, output)
        self.assertFalse(output.exists())

    def test_wrong_profile_rejected(self):
        report, output = self.case('profile', expected=dict(self.report['expected'], frames=999))
        with self.assertRaisesRegex(ValueError, 'profile'):
            build(self.media, report, output)
        self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
