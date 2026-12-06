import json
from pathlib import Path
import struct
import tempfile
import unittest
from tensor_structure import inspect_safetensors

class StructureTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.p=Path(d.name)/'sample.safetensors'
    def write(self,h,data=b'\0'*8):
        raw=h if isinstance(h,bytes) else json.dumps(h).encode()
        self.p.write_bytes(struct.pack('<Q',len(raw))+raw+data)
        return self.p
    def tensor(self,dtype='F32',shape=None,offsets=None):
        return {'dtype':dtype,'shape':[2] if shape is None else shape,'data_offsets':[0,8] if offsets is None else offsets}
    def reject(self,h,data=b'\0'*8):
        with self.assertRaises(ValueError):inspect_safetensors(self.write(h,data))
    def test_valid(self):self.assertEqual(inspect_safetensors(self.write({'w':self.tensor()}))['tensorCount'],1)
    def test_scalar(self):self.assertEqual(inspect_safetensors(self.write({'w':self.tensor(shape=[],offsets=[0,4])},b'\0'*4))['tensorCount'],1)
    def test_empty_tensor(self):self.assertEqual(inspect_safetensors(self.write({'a':self.tensor(shape=[0,2**40],offsets=[0,0]),'b':self.tensor()}))['tensorCount'],2)
    def test_bad_dtype(self):self.reject({'w':self.tensor(dtype='UNKNOWN')})
    def test_wrong_bytes(self):self.reject({'w':self.tensor(shape=[3])})
    def test_undersized_shape(self):self.reject({'w':self.tensor(shape=[1])})
    def test_huge_shape(self):self.reject({'w':self.tensor(shape=[2**62,2**62])})
    def test_bool_shape(self):self.reject({'w':self.tensor(shape=[True,2])})
    def test_duplicate_tensor(self):self.reject(b'{"w":{"dtype":"F32","shape":[2],"data_offsets":[0,8]},"w":{"dtype":"F32","shape":[2],"data_offsets":[0,8]}}')
    def test_duplicate_nested(self):self.reject(b'{"w":{"dtype":"F16","dtype":"F32","shape":[2],"data_offsets":[0,8]}}')
    def test_gap(self):self.reject({'w':self.tensor(shape=[1],offsets=[4,8])})
    def test_overlap(self):self.reject({'a':self.tensor(),'b':self.tensor()})
    def test_trailing(self):self.reject({'w':self.tensor()},b'\0'*9)
    def test_unknown_field(self):self.reject({'w':dict(self.tensor(),unexpected=True)})
    def test_metadata(self):self.reject({'__metadata__':{'author':5},'w':self.tensor()})
    def test_truncated(self):self.p.write_bytes(b'\x08');self.assertRaises(ValueError,inspect_safetensors,self.p)
    def test_bad_utf8(self):self.reject(b'{"\xff":0}')
    def test_non_object(self):self.reject(b'[]')
    def test_symlink(self):
        self.write({'w':self.tensor()});link=self.p.with_name('link.safetensors')
        try:link.symlink_to(self.p)
        except OSError:self.skipTest('symlink not available')
        self.assertRaises(ValueError,inspect_safetensors,link)

if __name__=='__main__':unittest.main(verbosity=2)
