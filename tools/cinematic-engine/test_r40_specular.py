import unittest,tempfile,struct,json
from pathlib import Path
import numpy as np
from specular_factors import payload,mixed_endpoints,schlick
from pbr_scene import Material,PBRScene,brdf
from gltf_pbr import GLBPBR
from environment import Environment
from test_r5 import fixture

def spec_fixture(path,ext):
    fixture(path);raw=path.read_bytes();n,kind=struct.unpack_from("<II",raw,12);doc=json.loads(raw[20:20+n])
    doc["materials"][0]["extensions"]=ext;doc["extensionsUsed"]=list(ext);doc["extensionsRequired"]=list(ext)
    js=json.dumps(doc,separators=(",",":")).encode();js+=b" "*((-len(js))%4);rest=raw[20+n:]
    path.write_bytes(struct.pack("<4sII",b"glTF",2,20+len(js)+len(rest))+struct.pack("<II",len(js),kind)+js+rest)

class R40SpecularMath(unittest.TestCase):
    def test_default(self):np.testing.assert_allclose(payload(),[.04,.04,.04,1])
    def test_zero_and_grazing(self):
        q=payload(2.42,0,[2,1,0]);np.testing.assert_array_equal(q,0)
        np.testing.assert_array_equal(schlick(q[:3],q[3],[0,1]),0)
    def test_clamp_before_weight(self):np.testing.assert_allclose(payload(1.5,.4,[100,1,0]),[.4,.016,0,.4])
    def test_metal_invariant(self):
        base=np.array([[.4,.3,.2]]);metal=np.ones(1)
        for f,c in [(0,[0,0,0]),(.5,[2,3,4]),(1,[1,1,1])]:
            lo,hi=mixed_endpoints(base,metal,2.42,f,c);np.testing.assert_allclose(lo,base);np.testing.assert_allclose(hi,1)
    def test_bad_values(self):
        for f,c in [(True,[1,1,1]),(2,[1,1,1]),(-1,[1,1,1]),(.5,[1,-1,1]),(.5,[1,1]),(.5,[1,"1",1]),(.5,[1,float("nan"),1])]:
            with self.assertRaises(ValueError):payload(1.5,f,c)

class R40SpecularIntegration(unittest.TestCase):
    def test_glb_and_ior(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"spec.glb";spec_fixture(p,{"KHR_materials_specular":{"specularFactor":.5,"specularColorFactor":[2,1,0]},"KHR_materials_ior":{"ior":2}})
            m=GLBPBR(p).surface(0,0)[2];np.testing.assert_allclose(m.specular_payload,[1/9,1/18,0,.5])
    def test_unsupported_nested_extension_and_unlit(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"spec.glb"
            for ext in ({"KHR_materials_specular":{"extensions":{"unsupported":{}}}},{"KHR_materials_specular":{},"KHR_materials_unlit":{}}):
                spec_fixture(p,ext)
                with self.assertRaises(ValueError):GLBPBR(p).surface(0,0)
    def test_cpu_direct_and_environment(self):
        n=np.array([[0.,0.,-1.]]);base=np.zeros((1,3));metal=np.zeros(1);rough=np.ones(1)*.5
        a=brdf(base,metal,rough,n,n,n,specular_factor=0);b=brdf(base,metal,rough,n,n,n,specular_color=(2,0,0))
        np.testing.assert_allclose(a,0);self.assertGreater(b[0,0],0);np.testing.assert_allclose(b[0,1:],0)
        e=Environment(np.ones((8,16,3)));a=e.shade(base,metal,rough,n,n,specular_factor=0);b=e.shade(base,metal,rough,n,n,specular_color=(2,0,0))
        np.testing.assert_allclose(a,0);self.assertGreater(b[0,0],0);np.testing.assert_allclose(b[0,1:],0)
    def test_composite_payload(self):
        from vulkan_composite import batches
        s=PBRScene(64,64,40,shadow_size=64);m=Material(specular_factor=.5,specular_color=(2,1,0))
        s.add([[-1,-1,3],[1,-1,3],[0,1,3]],[[0,1,2]],m)
        b,_=batches(s,include_specular=True);np.testing.assert_allclose(b[0][4],[.04,.02,0,.5])
        with self.assertRaises(ValueError):batches(s)
