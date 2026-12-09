import unittest,tempfile
from pathlib import Path
from importlib.util import find_spec
if any(find_spec(name) is None for name in ('torch','safetensors')):
    raise unittest.SkipTest("optional AI dependencies unavailable; neural checks not executed")
import torch
from train_midpoint_multiscale import NATIVE_HOLD,TRAIN,patches,native_scores,train
from midpoint_v2 import Midpoint

class MultiscaleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):torch.set_num_threads(2)
    def test_native_holdout_disjoint(self):
        a={n+d for n in TRAIN for d in (-1,0,1)};b={n+d for n in NATIVE_HOLD for d in (-1,0,1)}
        self.assertFalse(a&b);self.assertEqual(len(NATIVE_HOLD),60);self.assertFalse(b&set(range(720,841)))
    def test_patch_normalization(self):
        a=torch.full((2,3,3,40,44),128,dtype=torch.uint8);g=torch.Generator().manual_seed(1)
        q=patches(a,g,4);self.assertEqual(q.shape,(4,3,3,32,32));torch.testing.assert_close(q,torch.full_like(q,128/255))
        torch.testing.assert_close(patches(a.float()/255,g,4),q)
    def test_quantized_baseline(self):
        a=torch.full((2,3,16,24),40,dtype=torch.uint8);b=torch.full_like(a,80);y=torch.full_like(a,60)
        r=native_scores(Midpoint().eval(),torch.stack([a,b,y],1));self.assertEqual(r['modelMSE'],0);self.assertEqual(r['baselineMSE'],0);self.assertIsNone(r['improvementPercent'])
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'midpoint-v2-multiscale.safetensors';p.write_bytes(b'keep')
            with self.assertRaises(FileExistsError):train('unused',d,1)
            self.assertEqual(p.read_bytes(),b'keep')
if __name__=='__main__':unittest.main()
