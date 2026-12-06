import json,tempfile,unittest
from pathlib import Path
import numpy as np
from ai_quality_benchmark import CASES, W,H, scene,metrics,compare,prepare,evaluate,digest
from PIL import Image

class QualityTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        self.fixtures=self.root/'fixtures';self.outputs=self.root/'outputs';self.outputs.mkdir()
        self.manifest=prepare(self.fixtures)
    def candidates(self,kind):
        for row in self.manifest['cases']:
            case=row['id'];f=row['files'];p=self.outputs/f'{case}.webp'
            with Image.open(self.fixtures/f['target']['file']) as im:im.save(p,lossless=True)
            keys=['first','second'] if kind=='rife' else ['low']
            d={'backend':kind,'inputSHA256':[f[k]['sha256'] for k in keys],'outputSHA256':digest(p),'approved':False,'nativeFrame':False,'frameProvenance':'AI-interpolated-midpoint' if kind=='rife' else 'AI-upscaled'}
            p.with_suffix('.json').write_text(json.dumps(d))
    def test_exact_metrics(self):
        a=np.zeros((4,4,3),np.uint8);b=np.full_like(a,255)
        self.assertEqual(metrics(a,b)['mse'],1);self.assertEqual(metrics(a,b)['psnrDb'],0)
        self.assertTrue(metrics(a,a)['exact']);self.assertIsNone(metrics(a,a)['psnrDb'])
    def test_invalid_metrics(self):
        a=np.zeros((4,4,3),np.uint8)
        for b in (a[:2],a.astype(float),a[:,:,0]):
            with self.assertRaises(ValueError):metrics(a,b)
        with self.assertRaises(ValueError):metrics(a,a,np.ones((4,4),int))
    def test_static(self):
        a,b,c=(scene('static',t) for t in (-1,1,0));d=compare(c,c,a,a,b)
        self.assertEqual(d['motionPixels'],0);self.assertIsNone(d['motion']['candidate']);self.assertTrue(d['stable']['candidate']['exact'])
    def test_motion(self):
        a,b,c=(scene('occlusion',t) for t in (-1,1,0));d=compare(c,c,Image.blend(a,b,.5),a,b)
        self.assertGreater(d['motionPixels'],0);self.assertEqual(d['mseImprovementPercent'],100)
    def test_fixture_determinism(self):
        self.assertEqual(self.manifest,prepare(self.root/'repeat'))
    def test_refuse_overwrite(self):
        with self.assertRaises(FileExistsError):prepare(self.fixtures)
    def test_sr_exact_candidate(self):
        self.candidates('realesrgan');d=evaluate(self.fixtures,self.outputs,'realesrgan')
        self.assertEqual(len(d['cases']),4);self.assertTrue(all(c['metrics']['candidate']['exact'] for c in d['cases']));self.assertFalse(d['approved'])
    def test_midpoint_exact_candidate(self):
        self.candidates('rife');d=evaluate(self.fixtures,self.outputs,'rife')
        self.assertTrue(all(c['metrics']['candidate']['exact'] for c in d['cases']))
    def test_provenance(self):
        self.candidates('rife');p=self.outputs/'subpixel.json';d=json.loads(p.read_text());d['inputSHA256'].reverse();p.write_text(json.dumps(d))
        with self.assertRaisesRegex(ValueError,'provenance'):evaluate(self.fixtures,self.outputs,'rife')
    def test_output_tamper(self):
        self.candidates('realesrgan');p=self.outputs/'subpixel.webp';p.write_bytes(p.read_bytes()+b'x')
        with self.assertRaisesRegex(ValueError,'digest'):evaluate(self.fixtures,self.outputs,'realesrgan')
    def test_fixture_tamper(self):
        self.candidates('rife');p=self.fixtures/'subpixel-first.png';p.write_bytes(p.read_bytes()+b'x')
        with self.assertRaisesRegex(ValueError,'digest'):evaluate(self.fixtures,self.outputs,'rife')
if __name__=='__main__':unittest.main()
