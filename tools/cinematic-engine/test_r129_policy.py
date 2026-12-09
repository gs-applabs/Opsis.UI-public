import unittest
import numpy as np
from vulkan_cache_policy import VertexAdmission, PipelineObjects

class AdmissionTests(unittest.TestCase):
    def setUp(self):
        self.a=np.zeros((12,48),np.float32)
        self.role=('buffer','vertex',32)
        self.p=VertexAdmission(3)
    def test_second_frame_only(self):
        self.p.begin()
        self.assertFalse(self.p.admit(self.role,(self.a,)))
        self.assertFalse(self.p.admit(self.role,(self.a.copy(),)))
        self.p.begin()
        self.assertTrue(self.p.admit(self.role,(self.a.copy(),)))
    def test_dynamic(self):
        for i in range(10):
            self.p.begin();self.a[0,0]=i
            self.assertFalse(self.p.admit(self.role,(self.a,)))
        self.assertEqual(len(self.p.history),3)
    def test_dtype_shape_separate(self):
        self.p.begin();self.p.admit(self.role,(self.a,));self.p.begin()
        self.assertFalse(self.p.admit(self.role,(self.a.view(np.int32),)))
        self.assertFalse(self.p.admit(self.role,(self.a.reshape(24,24),)))
    def test_noncontiguous(self):
        b=self.a[:,::2];self.p.begin();self.assertFalse(self.p.admit(self.role,(b,)))
        self.p.begin();self.assertTrue(self.p.admit(self.role,(b.copy(),)))
    def test_nonvertex_immediate(self):
        self.assertTrue(self.p.admit(('buffer','material-uniform',64),(self.a,)))
        self.assertTrue(self.p.admit(('material-texture','rgba8unorm'),(self.a,)))
        self.assertFalse(self.p.history)
    def test_clear(self):
        self.p.begin();self.p.admit(self.role,(self.a,));self.p.clear();self.p.begin()
        self.assertFalse(self.p.admit(self.role,(self.a,)))

class PipelineTests(unittest.TestCase):
    def test_reuse_and_variant(self):
        p=PipelineObjects();a=p.get(('opaque',False),object)
        self.assertIs(a,p.get(('opaque',False),object))
        self.assertIsNot(a,p.get(('opaque',True),object))
        self.assertEqual((p.hits,p.creates),(1,2))
    def test_full_no_evict(self):
        p=PipelineObjects(1);a=p.get('a',object);b=p.get('b',object)
        self.assertIsNot(b,p.get('b',object));self.assertIs(a,p.get('a',object))
        self.assertEqual(p.bypasses,2)
    def test_factory_failure(self):
        p=PipelineObjects()
        def fail():raise RuntimeError('compile')
        with self.assertRaises(RuntimeError):p.get('a',fail)
        self.assertFalse(p.objects);self.assertEqual(p.creates,0)
    def test_clear(self):
        p=PipelineObjects();a=p.get('a',object);p.clear()
        self.assertIsNot(a,p.get('a',object))
    def test_invalid_limits(self):
        for n in (0,-1,True,513):
            with self.assertRaises(ValueError):VertexAdmission(n)
        for n in (0,-1,True,25):
            with self.assertRaises(ValueError):PipelineObjects(n)

if __name__=='__main__':unittest.main()
