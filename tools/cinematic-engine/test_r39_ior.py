import unittest,tempfile,struct,json
from pathlib import Path
import numpy as np
from pbr_scene import Material,PBRScene,dielectric_f0,brdf
from gltf_pbr import GLBPBR
from environment import Environment
from test_r5 import fixture

def ior_fixture(path,ior,unlit=False):
    fixture(path);raw=path.read_bytes();n,kind=struct.unpack_from("<II",raw,12);doc=json.loads(raw[20:20+n])
    ext={"KHR_materials_ior":{"ior":ior}}
    if unlit:ext["KHR_materials_unlit"]={}
    doc["materials"][0]["extensions"]=ext;doc["extensionsUsed"]=list(ext);doc["extensionsRequired"]=list(ext)
    js=json.dumps(doc,separators=(",",":")).encode();js+=b" "*((-len(js))%4);rest=raw[20+n:]
    path.write_bytes(struct.pack("<4sII",b"glTF",2,20+len(js)+len(rest))+struct.pack("<II",len(js),kind)+js+rest)

class R39IOR(unittest.TestCase):
    def test_fresnel(self):
        for ior,expected in [(1,0),(1.5,.04),(2.42,((2.42-1)/(2.42+1))**2),(0,1)]:
            self.assertAlmostEqual(dielectric_f0(ior),expected,places=12)
    def test_invalid(self):
        for ior in (-1,.5,float("nan"),float("inf"),True,"1.5"):
            with self.assertRaises(ValueError):Material(ior=ior)
    def test_actual_glb_extension(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"fixture.glb";ior_fixture(p,2.42)
            self.assertAlmostEqual(GLBPBR(p).surface(0,0)[2].ior,2.42)
            ior_fixture(p,0);self.assertEqual(GLBPBR(p).surface(0,0)[2].dielectric_f0,1)
    def test_exclusion(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"fixture.glb";ior_fixture(p,1.5,True)
            with self.assertRaisesRegex(ValueError,"incompatible"):GLBPBR(p).surface(0,0)
    def test_direct_and_metallic(self):
        n=np.array([[0.,0.,-1.]]);base=np.zeros((1,3));rough=np.array([.5])
        def shade(ior,metal):return brdf(base,np.array([metal]),rough,n,n,n,ior=ior,ambient=0.)
        self.assertGreater(float(shade(2.42,0)[0,0]),float(shade(1.5,0)[0,0]))
        np.testing.assert_array_equal(shade(2.42,1),shade(1.5,1))
    def test_environment(self):
        e=Environment(np.ones((8,16,3)));n=np.array([[0.,0.,-1.]])
        a=e.shade(np.zeros((1,3)),np.zeros(1),np.ones(1)*.5,n,n,ior=1)
        b=e.shade(np.zeros((1,3)),np.zeros(1),np.ones(1)*.5,n,n,ior=2.42)
        self.assertGreater(b[0,0],a[0,0])
    def test_gpu_factors(self):
        from vulkan_composite import batches
        s=PBRScene(64,64,40,shadow_size=64);m=Material(ior=2.42)
        s.add([[-1,-1,3],[1,-1,3],[0,1,3]],[[0,1,2]],m)
        b,_=batches(s);np.testing.assert_allclose(b[0][0][:,17],m.dielectric_f0)
    def test_cpu_frame(self):
        s=PBRScene(64,64,40,light=(0,0,-1),shadow_size=64)
        m=Material(ior=1,base_color=(0,0,0),roughness=.5)
        s.add([[-1,-1,3],[1,-1,3],[0,1,3]],[[0,1,2]],m)
        bg=np.zeros((64,64,3),np.uint8);a,_=s.render(bg);m.ior=2.42;b,_=s.render(bg)
        self.assertGreater(int(b[32,32,0]),int(a[32,32,0])+10)
