import tempfile,unittest
from pathlib import Path
import numpy as np
from importlib.util import find_spec
if any(find_spec(name) is None for name in ('torch','safetensors')):
    raise unittest.SkipTest("optional AI dependencies unavailable; neural checks not executed")
import torch
from compact_ai import model
from train_sr_mixed import TRAIN,HOLD,textures,pairs,patch_pair,train,base
from evaluate_sr_mixed import scores
from evaluate_sr_resolution import target,mse

class MixedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):torch.set_num_threads(2)
    def test_disjoint(self):
        self.assertEqual(len(TRAIN),24);self.assertEqual(len(HOLD),12);self.assertFalse(set(TRAIN)&set(HOLD))
    def test_texture_determinism(self):
        a=textures(8,torch.Generator().manual_seed(7));b=textures(8,torch.Generator().manual_seed(7))
        self.assertEqual(tuple(a.shape),(8,3,40,40));self.assertTrue(torch.equal(a,b));self.assertTrue(torch.isfinite(a).all());self.assertGreaterEqual(a.min(),0);self.assertLessEqual(a.max(),1)
    def test_patch_alignment(self):
        a=torch.rand(3,3,60,80);b=a+.2
        p,q=patch_pair(a,b,torch.Generator().manual_seed(9),8)
        self.assertEqual(tuple(p.shape),(8,3,40,40));torch.testing.assert_close(p-q,torch.full_like(p,.2))
    def test_wrong_video(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'wrong.webm';p.write_bytes(b'wrong')
            with self.assertRaisesRegex(ValueError,'identity'):pairs(p)
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'sr2-mixed.safetensors';p.write_bytes(b'keep')
            with self.assertRaises(FileExistsError):train('unused',d,1)
            self.assertEqual(p.read_bytes(),b'keep')
    def test_invalid_steps(self):
        for n in (False,0,1001):
            with self.assertRaises(ValueError):train('unused','unused',n)
    def test_zero_residual_matches_baseline(self):
        a=torch.rand(1,3,40,48);net=model('sr2').eval()
        for p in net.parameters():p.data.zero_()
        d,ims=scores(a,net,net)
        self.assertEqual(d['bicubic'],d['mixed']);self.assertEqual(d['improvementPercent']['mixed'],0)
        np.testing.assert_array_equal(ims['bicubic'],ims['mixed'])
    def test_metric(self):
        a=np.zeros((20,30,3),np.uint8);b=np.full_like(a,255)
        self.assertEqual(mse(a,b),1);self.assertEqual(mse(a,a),0)
        with self.assertRaises(ValueError):mse(a,b.astype(float))
    def test_resolution_fixture(self):
        q=target(1920,1080);self.assertEqual(q.shape,(1080,1920,3));self.assertEqual(q.dtype,np.uint8)
        np.testing.assert_array_equal(q,target(1920,1080))
        with self.assertRaises(ValueError):target(200,100)
if __name__=='__main__':unittest.main()
