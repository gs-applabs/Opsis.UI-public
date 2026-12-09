import unittest
from unittest.mock import patch
from importlib.util import find_spec
if any(find_spec(name) is None for name in ('torch',)):
    raise unittest.SkipTest("optional AI dependencies unavailable; neural checks not executed")
import torch
from torch import nn
import torch.nn.functional as F
from sr_tiles import tiled_sr2

class SRTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(2)
    def setUp(self):
        torch.manual_seed(112)
        self.net=nn.Sequential(nn.Conv2d(3,24,3,padding=1),nn.ReLU(),nn.Conv2d(24,24,3,padding=1),nn.ReLU(),nn.Conv2d(24,24,3,padding=1),nn.ReLU(),nn.Conv2d(24,3,3,padding=1)).eval()
        self.a=torch.rand(1,3,53,79)
    def test_exact_tiles(self):
        with torch.inference_mode():
            b=F.interpolate(self.a,scale_factor=2,mode='bicubic',align_corners=False).clamp(0,1);expected=(b+self.net(b)).clamp(0,1)
        for tile in (32,63,128,256):torch.testing.assert_close(tiled_sr2(self.net,self.a,tile),expected,rtol=1e-5,atol=2e-6)
    def test_large_nonmultiple(self):
        q=tiled_sr2(self.net,torch.rand(1,3,257,511),128);self.assertEqual(tuple(q.shape),(1,3,514,1022));self.assertTrue(torch.isfinite(q).all())
    def test_bad_input(self):
        for a in (torch.zeros(1,3,1081,8),torch.zeros(1,3,8,1921),self.a*2,self.a.double()):
            with self.assertRaises(ValueError):tiled_sr2(self.net,a)
    def test_bad_tile(self):
        with self.assertRaises(ValueError):tiled_sr2(self.net,self.a,31)
    def test_training_rejected(self):
        with self.assertRaises(ValueError):tiled_sr2(self.net.train(),self.a)
    def test_low_ram(self):
        with patch('resource_guard.available_ram',return_value=1):
            with self.assertRaisesRegex(RuntimeError,'RAM'):tiled_sr2(self.net,self.a)
if __name__=='__main__':unittest.main()
