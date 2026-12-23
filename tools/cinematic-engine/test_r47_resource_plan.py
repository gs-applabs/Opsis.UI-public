import unittest
import re
from pathlib import Path
from vulkan_resource_plan import plan,check_limits,MIB

class R47ResourcePlan(unittest.TestCase):
    def small(self,**kw):
        args=dict(width=64,height=64,shadow=64,batch_bytes=1024,vertex_max=576,storage_max=48,texture_max=2,environment_bytes=192)
        args.update(kw);return plan(**args)
    def test_exact_small(self):
        p=self.small();self.assertEqual(p['residentPayloadBytes'],1024+192+64*64*16)
        self.assertEqual(p['readbackAllowanceBytes'],2*64*64*4);self.assertFalse(p['physicalVRAMMeasured'])
    def test_4k(self):
        p=self.small(width=3840,height=2160,rows=16,shadow=2048)
        self.assertEqual(p['fragmentBytes'],15974400);self.assertLessEqual(p['fragmentBytes'],16*MIB)
        self.assertEqual(p['requirements']['max-bind-groups'],4);self.assertEqual(p['requirements']['max-storage-buffer-binding-size'],3840*16*8*32)
    def test_row_padding(self):
        p=self.small(width=65);self.assertEqual(p['readbackAllowanceBytes'],2*512*64)
    def test_invalid_budget(self):
        for kw in ({'capacity':0},{'capacity':True},{'rows':65},{'width':3841},{'batch_bytes':257*MIB},{'environment_bytes':MIB+1},{'storage_max':2048}):
            with self.assertRaises(ValueError):self.small(**kw)
    def test_fragment_cap(self):
        with self.assertRaisesRegex(ValueError,'fragment'):self.small(width=3840,height=2160,rows=256)
    def test_limits_exact(self):
        q=self.small()['requirements'];self.assertTrue(check_limits(q,q));self.assertTrue(check_limits(q,{k.replace('-','_'):v for k,v in q.items()}))
    def test_every_limit_rejection(self):
        q=self.small()['requirements']
        for k,v in q.items():
            with self.subTest(k=k):
                with self.assertRaisesRegex(RuntimeError,k):check_limits(q,{**q,k:v-1})
    def test_missing_and_invalid_limits(self):
        q=self.small()['requirements'];k='max-buffer-size'
        for v in (None,True,1.5,'1000000000'):
            with self.assertRaisesRegex(RuntimeError,k):check_limits(q,{**q,k:v})
        with self.assertRaisesRegex(RuntimeError,k):check_limits(q,{x:v for x,v in q.items() if x!=k})

class ShaderBindGroupTests(unittest.TestCase):
    def test_every_plan_requests_the_groups_the_material_shader_declares(self):
        source=(Path(__file__).with_name('vulkan_composite.py')).read_text(encoding='utf-8')
        needed=1+max(int(x) for x in re.findall(r'@group\((\d+)\)',source))
        for rows in (0,16):
            req=plan(128,96,128,1024,1024,1024,128,1024,rows,4)['requirements']
            self.assertEqual(req['max-bind-groups'],needed,rows)
            self.assertGreater(req['max-bind-groups-plus-vertex-buffers'],needed,rows)
