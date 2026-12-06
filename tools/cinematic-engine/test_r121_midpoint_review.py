import unittest,tempfile
from pathlib import Path
from importlib.util import find_spec
if any(find_spec(name) is None for name in ('torch','safetensors')):
    raise unittest.SkipTest("optional AI dependencies unavailable; neural checks not executed")
import torch
from train_midpoint_review import TRAIN,HOLD,decode_triplets,scores,train
from midpoint_v2 import Midpoint

class ReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):torch.set_num_threads(2)
    def test_disjoint_frame_neighborhoods(self):
        a={n+d for n in TRAIN for d in (-1,0,1)};b={n+d for n in HOLD for d in (-1,0,1)}
        self.assertFalse(a&b);self.assertEqual(len(TRAIN),60);self.assertEqual(len(HOLD),25);self.assertGreaterEqual(min(a|b),0);self.assertLess(max(a|b),1800)
    def test_wrong_video(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'bad.webm';p.write_bytes(b'wrong')
            with self.assertRaisesRegex(ValueError,'identity'):decode_triplets(p)
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'midpoint-v2-review.safetensors';p.write_bytes(b'keep')
            with self.assertRaises(FileExistsError):train('unused',d,1)
            self.assertEqual(p.read_bytes(),b'keep')
    def test_invalid_steps(self):
        for n in (False,0,1001):
            with self.assertRaises(ValueError):train('unused','unused',n)
    def test_baseline_and_invariants(self):
        a=torch.rand(2,3,16,24);b=torch.rand_like(a);y=(a+b)*.5
        r=scores(Midpoint().eval(),torch.stack([a,b,y],1));self.assertEqual(r['modelMSE'],0);self.assertIsNone(r['improvementPercent']);self.assertTrue(r['staticIdentity']);self.assertTrue(r['symmetric'])
    def test_nonfinite_rejected(self):
        a=torch.zeros(1,3,8,8)
        with self.assertRaisesRegex(RuntimeError,'invalid prediction'):scores(lambda x,y:torch.full_like(x,float('nan')),torch.stack([a,a,a],1))
if __name__=='__main__':unittest.main()
