import json
from pathlib import Path
import tempfile
import unittest
import torch
from midpoint_v2 import Midpoint,load_model,infer
from midpoint_tiles import tiled,image_candidate


class MidpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(2);root=Path(__file__).parent/'models';cls.weights=root/'midpoint-v2.safetensors';cls.sha=json.loads((root/'midpoint-v2.json').read_text())['weightsSHA256'];cls.net=load_model(cls.weights,cls.sha)
    def inputs(self):
        g=torch.Generator().manual_seed(85);return torch.rand((1,3,69,101),generator=g),torch.rand((1,3,69,101),generator=g)
    def test_symmetric(self):
        a,b=self.inputs();self.assertTrue(torch.equal(infer(self.net,a,b),infer(self.net,b,a)))
    def test_static_identity(self):
        a,_=self.inputs();self.assertTrue(torch.equal(infer(self.net,a,a),a))
    def test_tiled_equivalence(self):
        a,b=self.inputs();ref=infer(self.net,a,b)
        for tile in (32,47,128):torch.testing.assert_close(tiled(self.net,a,b,tile),ref,atol=2e-6,rtol=0)
    def test_tiled_static(self):
        a,_=self.inputs();self.assertTrue(torch.equal(tiled(self.net,a,a,32),a))
    def test_digest(self):
        with self.assertRaises(ValueError):load_model(self.weights,'0'*64)
    def test_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'changed.safetensors';p.write_bytes(self.weights.read_bytes()+b'x')
            with self.assertRaises(ValueError):load_model(p,self.sha)
    def test_shapes(self):
        a,b=self.inputs()
        for q in (b[:,:,:-1],b.double(),torch.full_like(b,float('nan')),b*3,torch.empty(1,3,8,3841)):
            with self.subTest(shape=q.shape),self.assertRaises(ValueError):tiled(self.net,a,q)
    def test_tile_limits(self):
        a,b=self.inputs()
        for n in (0,31,249,True):
            with self.subTest(n=n),self.assertRaises(ValueError):tiled(self.net,a,b,n)
    def test_unloaded_model_training_rejected(self):
        a,b=self.inputs()
        with self.assertRaises(ValueError):tiled(Midpoint(),a,b)

    def test_candidate_output(self):
        from PIL import Image
        import hashlib
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);a=root/'a.png';b=root/'b.png';Image.new('RGB',(101,69),(20,50,100)).save(a);Image.new('RGB',(101,69),(30,70,120)).save(b)
            out=root/'x-AI-MIDPOINT-CANDIDATE.webp'
            report=image_candidate(self.weights,self.sha,a,b,out,32)
            self.assertEqual((report['width'],report['height']),(101,69));self.assertFalse(report['nativeFrame']);self.assertFalse(report['approved']);self.assertFalse(report['installerEligible'])
            self.assertEqual(report['outputSHA256'],hashlib.sha256(out.read_bytes()).hexdigest());self.assertEqual(report,json.loads(out.with_suffix('.json').read_text()))
            with self.assertRaises(FileExistsError):image_candidate(self.weights,self.sha,a,b,out)
    def test_candidate_suffix(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):image_candidate(self.weights,self.sha,'a','b',Path(d)/'production.webp')


if __name__=='__main__':unittest.main()
