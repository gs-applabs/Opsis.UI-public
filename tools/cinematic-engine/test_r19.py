import tempfile,unittest,struct,json
from pathlib import Path
import numpy as np
from pbr_scene import Material,PBRScene,sample_material,mapped_normal,rotate_material_tangents,axis_material_tangents
from gltf_pbr import GLBPBR
from test_r5 import fixture

class R19Tests(unittest.TestCase):
    def tex(self):return np.array([[[1.,0.,0.],[0.,0.,1.]]])
    def test_select_uv(self):
        m=Material(base_texture=self.tex(),texture_uv_sets={'base_texture':1},samplers={'base_texture':(33071,33071,9728)})
        np.testing.assert_array_equal(sample_material(m,'base_texture',[[.25,.5,.75,.5]]),[[0,0,1]])
    def test_missing_uv(self):
        m=Material(base_texture=self.tex(),texture_uv_sets={'base_texture':1})
        with self.assertRaisesRegex(ValueError,'missing'):sample_material(m,'base_texture',[[.25,.5]])
    def scene(self,m,uv):
        s=PBRScene(64,64,50,shadow_size=64)
        s.add([[-1,-1,3],[1,-1,3],[0,1,3]],[[0,1,2]],m,uv,np.tile([0,0,-1.],(3,1)))
        return s
    def test_uv1_render(self):
        m=Material(base_color=(1,1,1),unlit=True,base_texture=self.tex(),texture_uv_sets={'base_texture':1},samplers={'base_texture':(33071,33071,9728)})
        a,_=self.scene(m,np.tile([.25,.5,.75,.5],(3,1))).render(np.zeros((64,64,3),np.uint8))
        self.assertEqual(tuple(a[32,32]),(255,0,0))
    def test_uv1_alpha_shadow(self):
        m=Material(alpha_mode='MASK',alpha_texture=np.array([[[1.],[0.]]]),texture_uv_sets={'alpha_texture':1},samplers={'alpha_texture':(33071,33071,9728)})
        s=self.scene(m,np.tile([.25,.5,.75,.5],(3,1)))
        self.assertTrue(np.isinf(s.shadow_map()[0]).all())
        self.assertTrue(np.isinf(s.render(np.zeros((64,64,3),np.uint8))[1]).all())
    def test_tangent_basis(self):
        m=Material(normal_texture=np.array([[[1.,.5,.5]]]))
        p=np.array([[0,0,3],[1,0,3],[0,1,3]])
        uv=np.array([[0,0],[1,0],[0,1]])
        n=mapped_normal(m,np.array([[0,0,1.]]),[[.5,.5]],p,uv,np.array([[0,1,0,1.]]))
        np.testing.assert_allclose(n,[[0,1,0]])
    def test_tangent_handedness(self):
        m=Material(normal_texture=np.array([[[.5,1.,.5]]]))
        p=np.array([[0,0,3],[1,0,3],[0,1,3]])
        uv=np.array([[0,0],[1,0],[0,1]])
        n=mapped_normal(m,np.array([[0,0,1.]]),[[.5,.5]],p,uv,np.array([[1,0,0,-1.]]))
        np.testing.assert_allclose(n,[[0,-1,0]])
    def test_bad_tangent(self):
        with self.assertRaises(ValueError):Material(tangents=[[1,0,0,0]])
    def test_tangent_rotate(self):
        m=Material(tangents=[[1,0,0,1]])
        q=rotate_material_tangents(m,{'axis':[0,0,1]},np.pi/2)
        np.testing.assert_allclose(q.tangents,[[0,1,0,1]],atol=1e-9)
        np.testing.assert_allclose(axis_material_tangents(m,[-1,1,1]).tangents,[[-1,0,0,-1]])
    def glb(self,path,missing=False):
        fixture(path);raw=path.read_bytes();n=struct.unpack_from('<I',raw,12)[0];doc=json.loads(raw[20:20+n]);b=raw[28+n:]
        prim=doc['meshes'][0]['primitives'][0];mat=doc['materials'][0]
        def add(a,typ):
            nonlocal b
            a=np.asarray(a,'<f4');off=len(b);b+=a.tobytes()
            vi=len(doc['bufferViews']);doc['bufferViews'].append({'buffer':0,'byteOffset':off,'byteLength':a.nbytes})
            ai=len(doc['accessors']);doc['accessors'].append({'bufferView':vi,'componentType':5126,'count':len(a),'type':typ});return ai
        if not missing:prim['attributes']['TEXCOORD_1']=add(np.tile([.75,.25],(3,1)),'VEC2')
        prim['attributes']['TANGENT']=add(np.tile([1,0,0,1],(3,1)),'VEC4')
        mat['pbrMetallicRoughness']['baseColorTexture']['extensions']={'KHR_texture_transform':{'texCoord':1}}
        doc['buffers'][0]['byteLength']=len(b)
        j=json.dumps(doc).encode();j+=b' '*(-len(j)%4)
        path.write_bytes(struct.pack('<4sII',b'glTF',2,28+len(j)+len(b))+struct.pack('<I4s',len(j),b'JSON')+j+struct.pack('<I4s',len(b),b'BIN\0')+b)
    def test_actual_glb(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'fixture.glb';self.glb(p);g=GLBPBR(p)
            a=g.surface(0,0);b=g.surface(0,1)
            self.assertEqual(a[3].shape,(3,4));np.testing.assert_allclose(a[3][:,2:],np.tile([.75,.75],(3,1)))
            self.assertEqual(a[2].texture_uv_sets['base_texture'],1)
            np.testing.assert_allclose(a[2].tangents,np.tile([1,0,0,1],(3,1)))
            np.testing.assert_allclose(b[2].tangents[0],[np.cos(.8),0,-np.sin(.8),1],atol=1e-6)
            self.assertIsNone(g.material(0).tangents)
    def test_import_missing_uv(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'fixture.glb';self.glb(p,True)
            with self.assertRaisesRegex(ValueError,'missing required UV'):GLBPBR(p).surface(0,0)


class R23UVTests(unittest.TestCase):
    def tex(self):
        return np.array([[[1.,0.,0.],[0.,0.,1.]]])

    def scene(self,mat,uv):
        s=PBRScene(64,64,50,shadow_size=64)
        s.add([[-1,-1,3],[1,-1,3],[0,1,3]],[[0,1,2]],mat,uv,np.tile([0,0,-1.],(3,1)))
        return s

    def test_select_uv7(self):
        m=Material(base_texture=self.tex(),texture_uv_sets={'base_texture':7},samplers={'base_texture':(33071,33071,9728)})
        uv=np.tile([.25,.5],8);uv[-2]=.75
        np.testing.assert_array_equal(sample_material(m,'base_texture',uv[None,:]),[[0,0,1]])

    def test_uv7_render(self):
        m=Material(base_color=(1,1,1),unlit=True,base_texture=self.tex(),texture_uv_sets={'base_texture':7},samplers={'base_texture':(33071,33071,9728)})
        uv=np.tile([.25,.5],(3,8));uv[:,-2]=.75
        a,_=self.scene(m,uv).render(np.zeros((64,64,3),np.uint8))
        self.assertEqual(tuple(a[32,32]),(255,0,0))

    def test_uv3_alpha_shadow(self):
        m=Material(alpha_mode='MASK',alpha_texture=np.array([[[1.],[0.]]]),texture_uv_sets={'alpha_texture':3},samplers={'alpha_texture':(33071,33071,9728)})
        uv=np.tile([.25,.5],(3,4));uv[:,-2]=.75
        s=self.scene(m,uv)
        self.assertTrue(np.isinf(s.shadow_map()[0]).all())
        self.assertTrue(np.isinf(s.render(np.zeros((64,64,3),np.uint8))[1]).all())

    def test_invalid_uv_budget(self):
        for index in (-1,8,True,1.5):
            with self.assertRaises(ValueError):Material(texture_uv_sets={'base_texture':index})
        for width in (0,3,18):
            with self.assertRaises(ValueError):self.scene(Material(),np.zeros((3,width)))

    def test_missing_high_set(self):
        m=Material(base_texture=self.tex(),texture_uv_sets={'base_texture':7})
        with self.assertRaisesRegex(ValueError,'missing'):self.scene(m,np.zeros((3,14)))

    def rewrite_fixture(self,path,index,include=True):
        R19Tests().glb(path)
        raw=path.read_bytes();n=struct.unpack_from('<I',raw,12)[0];doc=json.loads(raw[20:20+n]);b=raw[28+n:]
        attrs=doc['meshes'][0]['primitives'][0]['attributes']
        uv=attrs.pop('TEXCOORD_1')
        if include:attrs[f'TEXCOORD_{index}']=uv
        doc['materials'][0]['pbrMetallicRoughness']['baseColorTexture']['extensions']['KHR_texture_transform']['texCoord']=index
        j=json.dumps(doc).encode();j+=b' '*(-len(j)%4)
        path.write_bytes(struct.pack('<4sII',b'glTF',2,28+len(j)+len(b))+struct.pack('<I4s',len(j),b'JSON')+j+struct.pack('<I4s',len(b),b'BIN\0')+b)

    def test_actual_glb_uv7(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'fixture.glb';self.rewrite_fixture(p,7)
            surface=GLBPBR(p).surface(0,0)
            self.assertEqual(surface[3].shape,(3,16))
            self.assertEqual(surface[2].texture_uv_sets['base_texture'],7)
            np.testing.assert_allclose(surface[3][:,14:],np.tile([.75,.75],(3,1)))
            np.testing.assert_array_equal(surface[3][:,2:14],np.zeros((3,12)))

    def test_import_missing_high_uv(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'fixture.glb';self.rewrite_fixture(p,7,False)
            with self.assertRaisesRegex(ValueError,'missing required UV'):GLBPBR(p).surface(0,0)

    def test_import_unsupported_uv(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'fixture.glb';self.rewrite_fixture(p,8)
            with self.assertRaisesRegex(ValueError,'unsupported TEXCOORD'):GLBPBR(p).surface(0,0)
