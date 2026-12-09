import tempfile,unittest
from pathlib import Path
import numpy as np
from pbr_scene import sample,Material,sample_material,PBRScene
from gltf_motion import GLBMotion
from gltf_pbr import GLBPBR
from test_r5 import fixture

class R17Tests(unittest.TestCase):
    def tex(self):return np.array([[[0.],[1.]]])
    def test_linear_light(self):
        tex=self.tex()
        self.assertAlmostEqual(sample(tex,[[.5,.5]],srgb=True)[0,0],.5)
        self.assertAlmostEqual(sample(np.array([[[.25],[.75]]]),[[.5,.5]],srgb=True)[0,0],.286698824,places=7)
    def test_repeat(self):
        np.testing.assert_allclose(sample(self.tex(),[[.25,.5],[1.25,.5],[-.75,.5]]),0)
    def test_clamp(self):
        np.testing.assert_allclose(sample(self.tex(),[[-1,.5],[2,.5],[0,.5],[1,.5]],33071),[[0],[1],[0],[1]])
    def test_mirror(self):
        np.testing.assert_allclose(sample(self.tex(),[[.25,.5],[1.25,.5],[1.75,.5],[-.25,.5]],33648),[[0],[1],[0],[0]])
    def test_wrap_t(self):
        t=np.array([[[0.]],[[1.]]])
        np.testing.assert_allclose(sample(t,[[.5,2],[.5,-1]],10497,33071),[[0],[1]])
    def test_nearest(self):
        np.testing.assert_allclose(sample(self.tex(),[[.49,.5],[.51,.5]],filter_mode=9728),[[0],[1]])
    def test_material_color_and_alpha(self):
        m=Material(base_texture=np.tile(self.tex(),(1,1,3)),alpha_texture=self.tex(),samplers={'base_texture':(33071,33071,9728),'alpha_texture':(10497,10497,9729)})
        self.assertEqual(sample_material(m,'base_texture',[[1.25,.5]])[0,0],1)
        self.assertEqual(sample_material(m,'alpha_texture',[[1.25,.5]])[0,0],0)
    def test_bad_sampler(self):
        with self.assertRaises(ValueError):Material(samplers={'base_texture':(999,10497,9729)})
    def test_actual_glb_sampler(self):
        with tempfile.TemporaryDirectory() as t:
            for wrap in (33071,33648):
                p=Path(t)/'fixture.glb';fixture(p,wrap=wrap)
                g=GLBPBR(p);m=g.surface(0,0)[2]
                self.assertEqual(m.samplers['base_texture'],(wrap,10497,9729,9729))
                self.assertEqual(m.samplers['alpha_texture'],m.samplers['base_texture'])
    def test_noninteger_faces(self):
        s=PBRScene(64,64,40)
        with self.assertRaises(ValueError):s.add([[0,0,3],[1,0,3],[0,1,3]],[[0.,1.5,2.]])
    def sparse(self,ids=(0,2),base=False):
        g=GLBMotion.__new__(GLBMotion)
        idx=np.array(ids,np.uint8).tobytes();val=np.array([[1,2,3],[4,5,6]],'<f4').tobytes()
        data=idx+b'\0\0'+val
        views=[{'buffer':0,'byteOffset':0,'byteLength':len(idx)},{'buffer':0,'byteOffset':4,'byteLength':len(val)}]
        a={'componentType':5126,'count':3,'type':'VEC3','sparse':{'count':2,'indices':{'bufferView':0,'componentType':5121},'values':{'bufferView':1}}}
        if base:
            a['bufferView']=2;views.append({'buffer':0,'byteOffset':len(data),'byteLength':36});data+=np.full((3,3),9,'<f4').tobytes()
        g.bin=data;g.doc={'bufferViews':views,'accessors':[a]};return g
    def test_sparse_implicit(self):
        np.testing.assert_array_equal(self.sparse().accessor(0),[[1,2,3],[0,0,0],[4,5,6]])
    def test_sparse_dense(self):
        np.testing.assert_array_equal(self.sparse(base=True).accessor(0),[[1,2,3],[9,9,9],[4,5,6]])
    def test_sparse_bad_indices(self):
        for ids in ((2,0),(1,1),(0,3)):
            with self.assertRaisesRegex(ValueError,'sparse indices'):self.sparse(ids).accessor(0)
    def test_sparse_view_bounds(self):
        g=self.sparse();g.doc['bufferViews'][1]['byteLength']=20
        with self.assertRaisesRegex(ValueError,'bounds'):g.accessor(0)
    def test_allocation_guard(self):
        g=self.sparse();g.doc['accessors'][0]['count']=100_000_000
        with self.assertRaisesRegex(ValueError,'budget'):g.accessor(0)
    def test_implicit_zero(self):
        g=self.sparse();del g.doc['accessors'][0]['sparse']
        np.testing.assert_array_equal(g.accessor(0),np.zeros((3,3)))
    def test_sparse_normalized(self):
        g=GLBMotion.__new__(GLBMotion);g.bin=bytes([1,255])
        g.doc={'bufferViews':[{'byteOffset':0,'byteLength':1},{'byteOffset':1,'byteLength':1}],'accessors':[{'componentType':5121,'type':'SCALAR','count':3,'normalized':True,'sparse':{'count':1,'indices':{'bufferView':0,'componentType':5121},'values':{'bufferView':1}}}]}
        np.testing.assert_array_equal(g.accessor(0).ravel(),[0,1,0])

    def test_external_sparse_model(self):
        import json,base64,struct
        from asset_registry import git_blob
        path=Path(__file__).parent/'fixtures/sparse/SimpleSparseAccessor.gltf'
        self.assertEqual(git_blob(path),'ca69e2fa414a7b08f92b6190dfd66d0cc4771f22')
        doc=json.loads(path.read_text(encoding='utf-8'))
        uri=doc['buffers'][0].pop('uri')
        self.assertTrue(uri.startswith('data:') and ';base64,' in uri)
        raw=base64.b64decode(uri.split(',',1)[1],validate=True)
        self.assertEqual(len(raw),doc['buffers'][0]['byteLength'])
        # Convert only the embedded buffer to GLB for this offline test.
        js=json.dumps(doc).encode();js+=b' '*(-len(js)%4);raw+=b'\0'*(-len(raw)%4)
        blob=struct.pack('<4sII',b'glTF',2,28+len(js)+len(raw))+struct.pack('<I4s',len(js),b'JSON')+js+struct.pack('<I4s',len(raw),b'BIN\0')+raw
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'fixture.glb';p.write_bytes(blob);g=GLBPBR(p)
            v,faces,mat,uv,normals=g.surface(0,0)
            self.assertEqual(v.shape,(14,3));self.assertEqual(faces.shape,(12,3))
            self.assertEqual(v[:,1].max(),4.)
            dense=g._view_array(1,0,14,3,np.dtype('<f4'))
            self.assertEqual(np.count_nonzero(np.any(v!=dense,axis=1)),3)
            center=(v.min(0)+v.max(0))/2;v=(v-center)*[.5,-.5,1]+[0,0,4]
            scene=PBRScene(320,240,240,shadow_size=128)
            scene.add(v,faces,mat,uv,normals)
            image,depth=scene.render(np.zeros((240,320,3),np.uint8))
            self.assertGreater(np.isfinite(depth).sum(),100)
            self.assertGreater(image.sum(),0)
