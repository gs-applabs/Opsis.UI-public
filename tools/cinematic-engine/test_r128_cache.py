import tempfile
import unittest
from pathlib import Path
import numpy as np
from vulkan_immutable_cache import ImmutableGPUCache,MIB
from recipe_publication import staged_recipe

class Resource:
    def __init__(self):self.destroyed=0
    def destroy(self):self.destroyed+=1

class CacheTests(unittest.TestCase):
    def setUp(self):self.c=ImmutableGPUCache(1);self.frame=[];self.a=np.zeros((32,32,4),np.uint8)
    def get(self,a=None,role='texture'):
        def make():
            r=Resource();self.frame.append(r);return r
        return self.c.get(role,(self.a if a is None else a,),make,self.frame)
    def test_exact_across_frames(self):
        r=self.get();self.assertEqual(self.frame,[])
        self.assertIs(r,self.get(self.a.copy()));self.assertEqual(self.c.saved,self.a.nbytes)
        self.c.clear();self.assertEqual(r.destroyed,1)
    def test_mutation_and_role(self):
        r=self.get();self.a[0,0,0]=1
        self.assertIsNot(r,self.get());self.assertIsNot(r,self.get(np.zeros_like(self.a),'buffer'))
    def test_shape_and_dtype(self):
        r=self.get();self.assertIsNot(r,self.get(self.a.reshape(16,64,4)))
        self.assertIsNot(r,self.get(self.a.view(np.uint32)))
    def test_budget_full_does_not_evict_midframe(self):
        a=np.zeros(MIB,np.uint8);r=self.get(a);a[0]=1;b=self.get(a)
        self.assertEqual(self.c.resident,MIB);self.assertEqual(r.destroyed,0);self.assertIn(b,self.frame)
    def test_clear_before_next_frame(self):
        r=self.get();self.assertEqual(self.c.begin(512*MIB),512*MIB)
        self.assertEqual(r.destroyed,1);self.assertEqual(self.c.resets,1)
    def test_failed_creation(self):
        def fail():raise RuntimeError('upload failed')
        with self.assertRaises(RuntimeError):self.c.get('x',(self.a,),fail,self.frame)
        self.assertEqual(self.c.resident,0);self.assertFalse(self.c.entries)
    def test_zero_budget(self):
        self.c=ImmutableGPUCache(0);r=self.get();self.assertIn(r,self.frame);self.assertFalse(self.c.entries)
    def test_invalid_budget(self):
        for v in (-1,65,True):
            with self.assertRaises(ValueError):ImmutableGPUCache(v)
    def test_cleanup_all(self):
        class Bad(Resource):
            def destroy(self):raise RuntimeError('destroy')
        good=self.get()
        def make():
            r=Bad();self.frame.append(r);return r
        self.c.get('bad',(self.a,),make,self.frame)
        with self.assertRaises(ExceptionGroup):self.c.clear()
        self.assertEqual(good.destroyed,1);self.assertEqual(self.c.resident,0)

class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.p=Path(self.tmp.name)/'out.webm'
    def write(self,p):
        for s in ('.webm','.webp','.json'):p.with_suffix(s).write_bytes(b'draft')
    def test_success(self):
        with staged_recipe(self.p) as p:self.write(p);self.assertFalse(self.p.exists())
        self.assertTrue(all(self.p.with_suffix(s).exists() for s in ('.webm','.webp','.json')))
    def test_cleanup_failure(self):
        with self.assertRaises(RuntimeError):
            with staged_recipe(self.p) as p:self.write(p);raise RuntimeError('GPU cleanup failed')
        self.assertEqual(list(self.p.parent.iterdir()),[])
    def test_missing_report(self):
        with self.assertRaises(RuntimeError):
            with staged_recipe(self.p) as p:p.write_bytes(b'draft');p.with_suffix('.webp').write_bytes(b'draft')
        self.assertEqual(list(self.p.parent.iterdir()),[])
    def test_no_overwrite(self):
        self.p.write_bytes(b'old')
        with self.assertRaises(FileExistsError):
            with staged_recipe(self.p):pass
        self.assertEqual(self.p.read_bytes(),b'old')
    def test_preview(self):
        with staged_recipe(self.p,True) as p:p.with_suffix('.jpg').write_bytes(b'draft')
        self.assertTrue(self.p.with_suffix('.jpg').exists());self.assertFalse(self.p.exists())

if __name__=='__main__':unittest.main()
