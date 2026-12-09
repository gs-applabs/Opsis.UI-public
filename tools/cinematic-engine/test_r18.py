import tempfile,unittest,struct,json
from pathlib import Path
import numpy as np
from pbr_scene import Material,PBRScene,transform_uv,material_alpha,sample_material
from gltf_pbr import GLBPBR
from test_r5 import fixture

class R18Tests(unittest.TestCase):
    def render(self,mat,light=(0,0,-1),**kw):
        s=PBRScene(64,64,50,shadow_size=64,light=light,**kw)
        s.add([[-1,-1,3],[1,-1,3],[0,1,3]],[[0,1,2]],mat,[[0,0],[1,0],[.5,1]])
        return s.render(np.zeros((64,64,3),np.uint8))
    def test_unlit(self):
        m=Material(base_color=(.25,.25,.25),unlit=True)
        a,_=self.render(m,exposure=3,tone_map=True);b,_=self.render(m,light=(0,0,1))
        np.testing.assert_array_equal(a,b);self.assertEqual(tuple(a[32,32]),(137,137,137))
    def test_vertex_color(self):
        m=Material(base_color=(1,1,1),unlit=True,vertex_colors=np.tile([1,0,0,1],(3,1)))
        a,_=self.render(m);self.assertEqual(tuple(a[32,32]),(0,0,255))
    def test_vertex_alpha_mask(self):
        m=Material(unlit=True,alpha_mode='MASK',vertex_colors=np.tile([1,1,1,0],(3,1)))
        a,z=self.render(m);self.assertEqual(a.sum(),0);self.assertTrue(np.isinf(z).all())
    def test_vertex_alpha_blend(self):
        m=Material(base_color=(1,0,0),unlit=True,alpha_mode='BLEND',vertex_colors=np.tile([1,1,1,.5],(3,1)))
        a,_=self.render(m);self.assertEqual(int(a[32,32,2]),188)
    def test_vertex_alpha_shadow(self):
        s=PBRScene(64,64,50,shadow_size=64)
        s.add([[-1,-1,3],[1,-1,3],[0,1,3]],[[0,1,2]],Material(alpha_mode='MASK',vertex_colors=np.tile([1,1,1,0],(3,1))))
        self.assertTrue(np.isinf(s.shadow_map()[0]).all())
    def test_vertex_count(self):
        with self.assertRaisesRegex(ValueError,'count'):self.render(Material(vertex_colors=np.ones((2,4))))
    def test_bad_vertex_color(self):
        with self.assertRaises(ValueError):Material(vertex_colors=[[2,0,0,1]])
    def test_transform_offset(self):
        m=Material(texture_transforms={'base_texture':{'offset':[.25,.125]}})
        np.testing.assert_allclose(transform_uv(m,'base_texture',[[.1,.7]]),[[.35,.575]])
    def test_transform_rotation_scale(self):
        m=Material(texture_transforms={'base_texture':{'rotation':np.pi/2,'scale':[2,1]}})
        np.testing.assert_allclose(transform_uv(m,'base_texture',[[.25,1]]),[[0,.5]],atol=1e-8)
    def test_transform_sampling(self):
        m=Material(base_texture=np.array([[[0.,0.,0.],[1.,1.,1.]]]),samplers={'base_texture':(33071,33071,9728)},texture_transforms={'base_texture':{'offset':[.5,0]}})
        np.testing.assert_array_equal(sample_material(m,'base_texture',[[.25,.5]]),[[1,1,1]])
    def test_transform_bad(self):
        with self.assertRaises(ValueError):Material(texture_transforms={'base_texture':{'rotation':float('nan')}})
    def glb(self,path,kind):
        fixture(path)
        raw=path.read_bytes();n=struct.unpack_from('<I',raw,12)[0];doc=json.loads(raw[20:20+n]);b=raw[28+n:]
        prim=doc['meshes'][0]['primitives'][0];m=doc['materials'][0]
        if kind=='color':
            off=len(b);b+=bytes([255,0,0,128])*3
            vi=len(doc['bufferViews']);doc['bufferViews'].append({'buffer':0,'byteOffset':off,'byteLength':12})
            ai=len(doc['accessors']);doc['accessors'].append({'bufferView':vi,'componentType':5121,'normalized':True,'count':3,'type':'VEC4'})
            prim['attributes']['COLOR_0']=ai
        else:
            doc['extensionsRequired']=['KHR_materials_unlit','KHR_materials_emissive_strength','KHR_texture_transform']
            m['extensions']={'KHR_materials_unlit':{},'KHR_materials_emissive_strength':{'emissiveStrength':3}}
            m['emissiveFactor']=[.5,0,0]
            m['pbrMetallicRoughness']['baseColorTexture']['extensions']={'KHR_texture_transform':{'offset':[.25,0]}}
        doc['buffers'][0]['byteLength']=len(b)
        j=json.dumps(doc).encode();j+=b' '*(-len(j)%4)
        path.write_bytes(struct.pack('<4sII',b'glTF',2,28+len(j)+len(b))+struct.pack('<I4s',len(j),b'JSON')+j+struct.pack('<I4s',len(b),b'BIN\0')+b)
    def test_import_color(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'fixture.glb';self.glb(p,'color');g=GLBPBR(p)
            m=g.surface(0,0)[2]
            np.testing.assert_allclose(m.vertex_colors,np.tile([1,0,0,128/255],(3,1)))
            self.assertIsNone(g.material(0).vertex_colors)
    def test_import_extensions(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'fixture.glb';self.glb(p,'extensions');g=GLBPBR(p);m=g.surface(0,0)[2]
            self.assertTrue(m.unlit);self.assertEqual(m.emissive,(1.5,0,0))
            self.assertEqual(m.texture_transforms['alpha_texture'],{'offset':[.25,0]})
