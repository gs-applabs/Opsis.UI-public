import json,tempfile,unittest
from pathlib import Path
import struct,math
from shard_index import verify_shard_indexes

def write_fixture(path,name,shape,value):
    count=math.prod(shape);data=struct.pack('<f',value)*count
    header=json.dumps({name:{'dtype':'F32','shape':list(shape),'data_offsets':[0,len(data)]}},separators=(',',':')).encode('utf-8')
    header+=b' '*(-len(header)%8)
    path.write_bytes(struct.pack('<Q',len(header))+header+data)

class ShardTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        p=self.root/'transformer';p.mkdir();self.index=p/'model.safetensors.index.json'
        write_fixture(p/'a.safetensors','a',(2,3),0.)
        write_fixture(p/'b.safetensors','b',(2,),1.)
        self.files=[x.relative_to(self.root).as_posix() for x in p.iterdir()]+[self.index.relative_to(self.root).as_posix()]
    def check(self,mapping,total=32):
        self.index.write_text(json.dumps({'metadata':{'total_size':total},'weight_map':mapping}))
        return verify_shard_indexes(self.root,self.files)
    def test_exact(self):
        r=self.check({'a':'a.safetensors','b':'b.safetensors'});self.assertEqual(next(iter(r.values())),{'shards':2,'tensors':2,'tensorBytes':32})
    def test_wrong_mapping(self):
        with self.assertRaisesRegex(ValueError,'inventory'):self.check({'a':'b.safetensors','b':'a.safetensors'})
    def test_missing(self):
        with self.assertRaisesRegex(ValueError,'missing'):self.check({'a':'c.safetensors'})
    def test_traversal(self):
        with self.assertRaisesRegex(ValueError,'unsafe'):self.check({'a':'../a.safetensors'})
    def test_total(self):
        with self.assertRaisesRegex(ValueError,'total_size'):self.check({'a':'a.safetensors','b':'b.safetensors'},1)
    def test_duplicate(self):
        self.index.write_text('{"weight_map":{"a":"a.safetensors","a":"b.safetensors"}}')
        with self.assertRaisesRegex(ValueError,'duplicate'):verify_shard_indexes(self.root,self.files)
    def test_unsharded(self):
        self.assertEqual(verify_shard_indexes(self.root,self.files[:-1]),{})
if __name__=='__main__':unittest.main()
