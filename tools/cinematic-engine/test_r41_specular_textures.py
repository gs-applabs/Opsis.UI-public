import unittest,tempfile,struct,json
from pathlib import Path
import numpy as np
import cv2 as cv
from pbr_scene import Material,PBRScene,sample_specular,srgb_to_linear
from environment import Environment
from gltf_pbr import GLBPBR
from test_r40_specular import spec_fixture

class R41TextureIntegration(unittest.TestCase):
    def test_independent_uv_and_srgb(self):
        m=Material(specular_texture=np.array([[[0.],[1.]]]),specular_color_texture=np.array([[[.5,0,0],[0,.5,0]]]),texture_uv_sets={"specular_texture":1},samplers={"specular_texture":(33071,33071,9728),"specular_color_texture":(33071,33071,9728)})
        q=sample_specular(m,np.array([[.25,.5,.75,.5],[.75,.5,.25,.5]]))
        np.testing.assert_allclose(q,[[.04*srgb_to_linear(.5),0,0,1],[0,0,0,0]])
    def test_mipmaps(self):
        t=np.indices((8,8)).sum(0)%2
        m=Material(specular_texture=t[:,:,None].astype(float),specular_color_texture=np.repeat(t[:,:,None],3,axis=2).astype(float),samplers={k:(10497,10497,9729,9987) for k in ("specular_texture","specular_color_texture")})
        uv=np.array([[.5,.5]]);d=np.ones_like(uv)
        np.testing.assert_allclose(sample_specular(m,uv,(d,d),{}),[[.01,.01,.01,.5]],atol=1e-6)
    def test_actual_glb(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"spec.glb"
            spec_fixture(p,{"KHR_materials_specular":{"specularTexture":{"index":0},"specularColorTexture":{"index":0}}})
            m=GLBPBR(p).surface(0,0)[2]
            np.testing.assert_array_equal(m.specular_texture,1)
            self.assertEqual(m.specular_color_texture.shape,(4,4,3))
    def test_embedded_alpha_channel(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"rgba.glb"
            spec_fixture(p,{"KHR_materials_specular":{"specularTexture":{"index":1},"specularColorTexture":{"index":1}}})
            raw=p.read_bytes();n,kind=struct.unpack_from("<II",raw,12);doc=json.loads(raw[20:20+n])
            size,bkind=struct.unpack_from("<II",raw,20+n);binary=raw[28+n:28+n+size]
            rgba=np.full((2,2,4),[32,64,128,96],np.uint8)
            ok,encoded=cv.imencode(".png",rgba);self.assertTrue(ok)
            off=len(binary);binary+=encoded.tobytes();binary+=b"\0"*((-len(binary))%4)
            doc["bufferViews"].append({"buffer":0,"byteOffset":off,"byteLength":len(encoded)})
            doc["images"].append({"bufferView":len(doc["bufferViews"])-1,"mimeType":"image/png"})
            doc["textures"].append({"source":len(doc["images"])-1})
            doc["buffers"][0]["byteLength"]=len(binary)
            js=json.dumps(doc,separators=(",",":")).encode();js+=b" "*((-len(js))%4)
            p.write_bytes(struct.pack("<4sII",b"glTF",2,28+len(js)+len(binary))+struct.pack("<II",len(js),kind)+js+struct.pack("<II",len(binary),bkind)+binary)
            m=GLBPBR(p).surface(0,0)[2]
            np.testing.assert_allclose(m.specular_texture,96/255)
            np.testing.assert_allclose(m.specular_color_texture[0,0],[128/255,64/255,32/255])
    def test_missing_uv(self):
        s=PBRScene(64,64,40)
        with self.assertRaises(ValueError):s.add([[-1,-1,3],[1,-1,3],[0,1,3]],[[0,1,2]],Material(specular_texture=np.ones((1,1,1))))
    def test_real_cpu_frame_and_environment(self):
        s=PBRScene(64,64,40,light=(0,0,-1),shadow_size=64)
        m=Material(base_color=(0,0,0),roughness=.5,specular_texture=np.zeros((1,1,1)),specular_color_texture=np.array([[[1.,0,0]]]))
        s.add([[-1,-1,3],[1,-1,3],[0,1,3]],[[0,1,2]],m,[[0,0],[1,0],[.5,1]])
        bg=np.zeros((64,64,3),np.uint8)
        for e in (None,Environment(np.ones((8,16,3)))):
            s.environment=e;m.specular_texture[:]=0;a,_=s.render(bg)
            m.specular_texture[:]=1;b,_=s.render(bg)
            self.assertGreater(int(b[32,32,2]),int(a[32,32,2])+10);self.assertLessEqual(int(b[32,32,0]),1)
    def test_vulkan_fail_closed(self):
        from vulkan_composite import batches
        s=PBRScene(64,64,40);s.add([[-1,-1,3],[1,-1,3],[0,1,3]],[[0,1,2]],Material(specular_texture=np.ones((1,1,1))),[[0,0],[1,0],[.5,1]])
        with self.assertRaisesRegex(ValueError,"extended Vulkan map payload"):batches(s,include_specular=True)
        b,_=batches(s,include_specular=True,include_maps=True);self.assertEqual(len(b[0][1]),8)

    def test_vulkan_independent_uv_payload(self):
        from vulkan_composite import batches
        s=PBRScene(64,64,40,shadow_size=64)
        m=Material(specular_texture=np.full((2,2,1),.25),specular_color_texture=np.full((2,2,3),.5),texture_uv_sets={"specular_texture":1},specular_color=(100,1,1),specular_factor=.5)
        uv=np.array([[0,0,.1,.2],[1,0,.3,.4],[.5,1,.5,.6]])
        s.add([[-1,-1,3],[1,-1,3],[0,1,3]],[[0,1,2]],m,uv)
        b,_=batches(s,include_specular=True,include_maps=True)
        data,tex,_,_,_,extra,uniform=b[0]
        self.assertEqual(data.shape,(3,48))
        np.testing.assert_allclose(extra,np.column_stack([uv[:,2],1-uv[:,3],uv[:,0],1-uv[:,1]]))
        np.testing.assert_allclose(uniform[:5],[4,.04,.04,.5,1])
        self.assertEqual(tex[6][2],"rgba8unorm");self.assertEqual(tex[7][2],"rgba8unorm-srgb")
        np.testing.assert_array_equal(tex[6][0][0][0,0],[64,64,64,255])
