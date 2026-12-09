"""Opt-in regression of R86 guard behavior and actual decoded candidate provenance."""
import hashlib,json,re,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from ai_video_sequence import render_candidate,settings
from playback_variant import probe,validate

ROOT=Path(__file__).parent
WEIGHTS=ROOT/'models/midpoint-v2.safetensors'
SHA='4d51b9729d50f5eb7198a02068376ef6c3b71f0983695bda4bd9978166467c7f'

class SequenceTests(unittest.TestCase):
    def test_settings(self):
        self.assertEqual(settings(256,144,30,600),900)
        self.assertEqual(settings(1920,1080,1,180),30)
    def test_bad_settings(self):
        for args in ((128,128,30,600),(256,144,0,600),(256,144,31,600),(256,144,1,7201),(256,144,True,600)):
            with self.subTest(args=args),self.assertRaises(ValueError):settings(*args)
    def test_suffix(self):
        with TemporaryDirectory() as d,self.assertRaises(ValueError):render_candidate(WEIGHTS,SHA,Path(d)/'production.webm')
    def test_existing(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'x-AI-VIDEO-CANDIDATE.webm';p.write_bytes(b'preserve')
            with self.assertRaises(FileExistsError):render_candidate(WEIGHTS,SHA,p)
            self.assertEqual(p.read_bytes(),b'preserve')
    def test_ram_guard(self):
        with TemporaryDirectory() as d,patch('ai_video_sequence.available_ram',return_value=None):
            p=Path(d)/'x-AI-VIDEO-CANDIDATE.webm'
            with self.assertRaisesRegex(RuntimeError,'RAM'):render_candidate(WEIGHTS,SHA,p,seconds=1)
            self.assertFalse(p.exists())
    def test_disk_guard(self):
        with TemporaryDirectory() as d:
            with self.assertRaisesRegex(RuntimeError,'disk'):render_candidate(WEIGHTS,SHA,Path(d)/'x-AI-VIDEO-CANDIDATE.webm',3840,2160,30)
    def test_weight_guard(self):
        with TemporaryDirectory() as d,patch('ai_video_sequence.available_ram',return_value=8*1024**3):
            p=Path(d)/'x-AI-VIDEO-CANDIDATE.webm'
            with self.assertRaisesRegex(ValueError,'digest'):render_candidate(WEIGHTS,'0'*64,p,seconds=1)
            self.assertFalse(p.exists())
    def test_actual_sequence(self):
        p=ROOT/'R86-30S-AI-VIDEO-CANDIDATE.webm';doc=json.loads(p.with_suffix('.json').read_text())
        self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),doc['mediaSHA256'])
        self.assertEqual(doc['weightsSHA256'],SHA)
        actual=validate(probe(p,'ffprobe'),(256,144,60),30);self.assertEqual(actual['decodedFrames'],1800)
        entries=doc['frameProvenance'];self.assertEqual(len(entries),1800)
        for i,e in enumerate(entries):
            self.assertEqual(e['index'],i);self.assertAlmostEqual(e['ptsSeconds'],i/60)
            self.assertEqual(e['sourceIndices'],[i//2] if i%2==0 else [i//2,i//2+1])
            self.assertEqual(e['provenance'],'native-render' if i%2==0 else 'AI-interpolated-midpoint')
            self.assertRegex(e['preEncodeSHA256'],r'^[0-9a-f]{64}$')
        self.assertEqual(doc['endpointSourceSHA256'],entries[0]['preEncodeSHA256'])
        self.assertEqual(doc['quality']['referenceFrames'],900)
        for flag in ('approved','productionEligible','installerEligible','seamlessLoopCertified'):self.assertIs(doc[flag],False)

if __name__=='__main__':unittest.main(verbosity=2)
