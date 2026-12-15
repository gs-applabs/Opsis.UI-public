import unittest
import copy
import json
import struct
import tempfile
from pathlib import Path
import numpy as np
from gltf_topology import triangle_faces, MaterialVariants
from gltf_motion import GLBMotion
from gltf_pbr import GLBPBR

E='KHR_materials_variants'

def doc_fixture():
    p={'attributes':{'POSITION':0},'mode':5,'material':0,
       'extensions':{E:{'mappings':[{'material':1,'variants':[0]}]}}}
    return {'asset':{'version':'2.0'},'extensionsUsed':[E],'extensionsRequired':[E],
            'extensions':{E:{'variants':[{'name':'Winter'},{'name':'Summer'}]}},
            'materials':[{'pbrMetallicRoughness':{'baseColorFactor':[1,0,0,1]}},
                         {'pbrMetallicRoughness':{'baseColorFactor':[0,0,1,1]}}],
            'nodes':[{'mesh':0}],'meshes':[{'primitives':[p]}],
            'buffers':[{'byteLength':48}],
            'bufferViews':[{'buffer':0,'byteOffset':0,'byteLength':48}],
            'accessors':[{'bufferView':0,'componentType':5126,'count':4,'type':'VEC3'}]}

def write_glb(path, doc, extra=b''):
    raw=np.array([[-1,-1,3],[1,-1,3],[-1,1,3],[1,1,3]],'<f4').tobytes()+extra
    doc['buffers'][0]['byteLength']=len(raw)
    raw+=b'\0'*(-len(raw)%4)
    js=json.dumps(doc).encode();js+=b' '*(-len(js)%4)
    path.write_bytes(struct.pack('<4sII',b'glTF',2,28+len(js)+len(raw))+struct.pack('<I4s',len(js),b'JSON')+js+struct.pack('<I4s',len(raw),b'BIN\0')+raw)

class R135Tests(unittest.TestCase):
    def test_strip(self):
        np.testing.assert_array_equal(triangle_faces([0,1,2,3],4,5),[[0,1,2],[2,1,3]])
    def test_fan(self):
        np.testing.assert_array_equal(triangle_faces([0,1,2,3],4,6),[[0,1,2],[0,2,3]])
    def test_list(self):
        np.testing.assert_array_equal(triangle_faces([2,1,0],3),[[2,1,0]])
    def test_degenerate_strip_parity(self):
        np.testing.assert_array_equal(triangle_faces([0,1,2,2,3,4],5,5)[-1],[3,2,4])
    def test_invalid_topology(self):
        for args in [([0,1,3],3,4),([0,-1,2],3,4),([0,1,2,3],4,4),
                     ([0,1,2],3,1),([0.,1.,2.],3,4),([0,1],3,5)]:
            with self.subTest(args=args), self.assertRaises(ValueError):triangle_faces(*args)
    def test_material_default_and_fallback(self):
        d=doc_fixture();p=d['meshes'][0]['primitives'][0]
        self.assertEqual(MaterialVariants(d).material_for(p),0)
        self.assertEqual(MaterialVariants(d,'Winter').material_for(p),1)
        self.assertEqual(MaterialVariants(d,'Summer').material_for(p),0)
    def test_bad_selection(self):
        d=doc_fixture()
        for name in ('Unknown',True,0):
            with self.assertRaises(ValueError):MaterialVariants(d,name)
        d['extensions'][E]['variants'][1]['name']='Winter'
        with self.assertRaises(ValueError):MaterialVariants(d,'Winter')
    def test_bad_mapping(self):
        for mapping in ({'material':-1,'variants':[0]},{'material':1,'variants':[2]},
                        {'material':1,'variants':[0,0]},{'material':1,'variants':[True]}):
            d=doc_fixture();d['meshes'][0]['primitives'][0]['extensions'][E]['mappings']=[mapping]
            with self.assertRaises(ValueError):MaterialVariants(d)
    def test_actual_glb_variant(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'fixture.glb';write_glb(p,doc_fixture())
            a=GLBPBR(p);b=GLBPBR(p,material_variant='Winter')
            np.testing.assert_array_equal(a.surface(0,0)[1],[[0,1,2],[2,1,3]])
            self.assertEqual(tuple(a.surface(0,0)[2].base_color),(1,0,0))
            self.assertEqual(tuple(b.surface(0,0)[2].base_color),(0,0,1))
    def test_actual_glb_indexed_fan_and_bad_indices(self):
        d=doc_fixture();p=d['meshes'][0]['primitives'][0];p['mode']=6;p['indices']=1
        d['bufferViews'].append({'buffer':0,'byteOffset':48,'byteLength':4})
        d['accessors'].append({'bufferView':1,'componentType':5121,'count':4,'type':'SCALAR'})
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'fixture.glb';write_glb(path,d,bytes([0,1,3,2]))
            np.testing.assert_array_equal(GLBMotion(path).primitive(0,0)[1],[[0,1,3],[0,3,2]])
            write_glb(path,d,bytes([0,1,255,2]))
            with self.assertRaises(ValueError):GLBMotion(path).primitive(0,0)

if __name__=='__main__':unittest.main()
