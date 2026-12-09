import json
from pathlib import Path
import tempfile
import unittest
import torch
from PIL import Image
from compact_ai import infer,load_candidate,sha,image_candidate,train

ROOT=Path(__file__).parent/'models'

class CandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(2)
    def weights(self,kind):
        p=ROOT/(kind+'.safetensors'); d=json.loads((ROOT/(kind+'.json')).read_text());return p,d['weightsSHA256']
    def test_sr(self):
        p,h=self.weights('sr2');a=torch.rand(1,3,16,24);q=infer('sr2',p,h,a);self.assertEqual(tuple(q.shape),(1,3,32,48));self.assertTrue(torch.isfinite(q).all());self.assertGreaterEqual(q.min(),0);self.assertLessEqual(q.max(),1)
    def test_midpoint(self):
        p,h=self.weights('midpoint');a=torch.rand(1,6,16,24);q=infer('midpoint',p,h,a);self.assertEqual(tuple(q.shape),(1,3,16,24))
    def test_digest(self):
        p,h=self.weights('sr2')
        with self.assertRaises(ValueError):load_candidate('sr2',p,'0'*64)
    def test_wrong_architecture(self):
        p,h=self.weights('sr2')
        with self.assertRaises(ValueError):load_candidate('midpoint',p,h)
    def test_invalid_inputs(self):
        p,h=self.weights('sr2')
        for a in (torch.zeros(2,3,16,16),torch.zeros(1,3,257,16),torch.full((1,3,16,16),float('nan')),torch.ones(1,3,16,16)*2,torch.zeros(1,6,16,16)):
            with self.subTest(shape=a.shape),self.assertRaises(ValueError):infer('sr2',p,h,a)
    def test_deterministic_inference(self):
        p,h=self.weights('sr2');a=torch.rand(1,3,16,16);self.assertTrue(torch.equal(infer('sr2',p,h,a),infer('sr2',p,h,a)))
    def test_image_outputs(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);a=root/'a.png';b=root/'b.png';Image.new('RGB',(16,24),(20,50,100)).save(a);Image.new('RGB',(16,24),(30,70,120)).save(b)
            for k,second,size in [('sr2',None,(32,48)),('midpoint',b,(16,24))]:
                p,h=self.weights(k);out=root/(k+'-AI-CANDIDATE.webp');d=image_candidate(k,p,h,a,out,second);self.assertEqual((d['width'],d['height']),size);self.assertEqual(d['outputSHA256'],sha(out));self.assertFalse(d['nativeFrame']);self.assertFalse(d['approved']);self.assertFalse(d['installerEligible']);self.assertEqual(d,json.loads(out.with_suffix('.json').read_text()));self.assertEqual(d['inputSHA256'],[sha(a)]+([sha(b)] if second else []))
                with self.assertRaises(FileExistsError):image_candidate(k,p,h,a,out,second)
    def test_mismatch_and_suffix(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);a=root/'a.png';b=root/'b.png';Image.new('RGB',(16,24)).save(a);Image.new('RGB',(16,16)).save(b);p,h=self.weights('midpoint')
            with self.assertRaisesRegex(ValueError,'dimension mismatch'):image_candidate('midpoint',p,h,a,root/'x-AI-CANDIDATE.webp',b)
            with self.assertRaises(ValueError):image_candidate('midpoint',p,h,a,root/'x.webp',b)
    def test_training_no_overwrite(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'sr2.safetensors';p.write_bytes(b'keep')
            with self.assertRaises(FileExistsError):train('sr2',t,1)
            self.assertEqual(p.read_bytes(),b'keep')

if __name__=='__main__':unittest.main()
