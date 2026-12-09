import os
import threading
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import numpy as np
from vulkan_reuse import MaterialReuse,VulkanSession

class Device:
    def __init__(self):self.destroyed=0
    def destroy(self):self.destroyed+=1
class Adapter:
    def __init__(self,kind='cpu'):
        self.info={'backend_type':'Vulkan','adapter_type':kind};self.requests=0;self.d=Device()
    def request_device_sync(self):self.requests+=1;return self.d

def gpu(*adapters):return SimpleNamespace(gpu=SimpleNamespace(enumerate_adapters_sync=lambda:list(adapters)))

class ReuseTests(unittest.TestCase):
    def setUp(self):self.a=np.full((8,8,4),255,np.uint8);self.p=MaterialReuse()
    def test_exact_texture(self):
        x=self.p.texture('rgba8unorm',[self.a],object)
        self.assertIs(x,self.p.texture('rgba8unorm',[self.a.copy()],object))
        self.assertEqual(self.p.report()['avoidedMaterialUploadBytes'],256)
    def test_format_separate(self):
        self.assertIsNot(self.p.texture('rgba8unorm',[self.a],object),self.p.texture('rgba8unorm-srgb',[self.a],object))
    def test_mips_and_content(self):
        x=self.p.texture('rgba8unorm',[self.a],object)
        b=self.a.copy();b[0,0,0]=0
        self.assertIsNot(x,self.p.texture('rgba8unorm',[b],object))
        self.assertIsNot(x,self.p.texture('rgba8unorm',[self.a,self.a[:4,:4].copy()],object))
    def test_sampler(self):
        x=self.p.sampler((1,2,3,4,0),object)
        self.assertIs(x,self.p.sampler((1,2,3,4,0),object))
        self.assertIsNot(x,self.p.sampler((1,2,3,4,1),object))
    def test_failed_creation_not_cached(self):
        def fail():raise RuntimeError('upload failed')
        with self.assertRaises(RuntimeError):self.p.texture('rgba8unorm',[self.a],fail)
        self.p.texture('rgba8unorm',[self.a],object)
        self.assertEqual(self.p.texture_creates,1)
    def test_noncontiguous(self):
        with self.assertRaises(ValueError):self.p.texture('rgba8unorm',[self.a[:,::2]],object)
    def test_session_one_device(self):
        a=Adapter();s=VulkanSession('software')
        with s:
            for _ in range(5):self.assertIs(s.device(s.adapter(gpu(a),'software',0)),a.d)
            self.assertEqual(a.requests,1);self.assertEqual(a.d.destroyed,0)
        self.assertEqual(a.d.destroyed,1)
        with self.assertRaises(RuntimeError):s.device(a)
    def test_mismatch_and_cpu_guard(self):
        with VulkanSession('hardware') as s:
            with self.assertRaises(ValueError):s.check('software',0)
            with patch.dict(os.environ,{'OPSIS_CPU_ONLY':'1'}):
                with self.assertRaises(RuntimeError):s.check('hardware',0)
    def test_foreign_thread(self):
        errors=[]
        with VulkanSession('software') as s:
            def run():
                try:s.check('software',0)
                except RuntimeError as e:errors.append(str(e))
            t=threading.Thread(target=run);t.start();t.join()
        self.assertEqual(len(errors),1)
    def test_exception_cleanup(self):
        a=Adapter()
        with self.assertRaisesRegex(ValueError,'render'):
            with VulkanSession('software') as s:
                s.device(s.adapter(gpu(a),'software',0));raise ValueError('render')
        self.assertEqual(a.d.destroyed,1)
    def test_no_adapter_fallback(self):
        with VulkanSession('software',1) as s:
            with self.assertRaises(RuntimeError):s.adapter(gpu(Adapter()),'software',1)
    def test_foreign_adapter(self):
        with VulkanSession('software') as s:
            s.adapter(gpu(Adapter()),'software',0)
            with self.assertRaises(ValueError):s.device(Adapter())

if __name__=='__main__':unittest.main()
