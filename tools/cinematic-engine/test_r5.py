import unittest,tempfile,struct,json,hashlib
from pathlib import Path
import numpy as np
import cv2 as cv
from environment import Environment
from gltf_pbr import GLBPBR
from pbr_scene import Material,PBRScene
from plate import PlateScene

def fixture(path,alpha='OPAQUE',wrap=10497,opacity=1.,front=False):
    doc={'asset':{'version':'2.0'},'nodes':[{'mesh':0,'skin':0},{'translation':[0,0,3]}],'meshes':[{'primitives':[]}],'skins':[{'joints':[1]}],'animations':[{'samplers':[{}],'channels':[{'sampler':0,'target':{'node':1,'path':'rotation'}}]}],'bufferViews':[],'accessors':[],'materials':[{'alphaMode':alpha,'pbrMetallicRoughness':{'baseColorTexture':{'index':0},'baseColorFactor':[1,1,1,opacity],'metallicFactor':.7,'roughnessFactor':.4}},{'pbrMetallicRoughness':{'baseColorFactor':[.2,.7,.1,1],'metallicFactor':0}}],'textures':[{'source':0,'sampler':0}],'samplers':[{'wrapS':wrap}],'images':[]};parts=[]
    def buf(raw):
        off=sum(map(len,parts));pad=(-off)%4;parts.append(b'\0'*pad);off+=pad;i=len(doc['bufferViews']);doc['bufferViews'].append({'buffer':0,'byteOffset':off,'byteLength':len(raw)});parts.append(raw);return i
    def ac(a,typ,component):
        i=len(doc['accessors']);doc['accessors'].append({'bufferView':buf(a.tobytes()),'componentType':component,'count':len(a),'type':typ});return i
    attrs={'POSITION':ac(np.array([[-.7,-.5,0],[.7,-.5,0],[0,.7,0]],'<f4'),'VEC3',5126),'NORMAL':ac(np.tile(np.array([0,0,-1],'<f4'),(3,1)),'VEC3',5126),'TEXCOORD_0':ac(np.array([[0,0],[1,0],[.5,1]],'<f4'),'VEC2',5126),'JOINTS_0':ac(np.zeros((3,4),'<u2'),'VEC4',5123),'WEIGHTS_0':ac(np.tile(np.array([1,0,0,0],'<f4'),(3,1)),'VEC4',5126)}
    doc['meshes'][0]['primitives']=[{'attributes':attrs,'material':0},{'attributes':dict(attrs,POSITION=ac(np.array([[.7,-.5,0],[1.2,-.5,0],[1.0,.4,0]],'<f4'),'VEC3',5126)),'material':1}]
    # Since R149 glTF materials are single-sided by default: front=True winds both triangles towards the camera,
    # matching their -Z vertex normals.
    if front:
        order=ac(np.array([0,2,1],'<u2'),'SCALAR',5123)
        for prim in doc['meshes'][0]['primitives']:prim['indices']=order
    s=doc['animations'][0]['samplers'][0];s['input']=ac(np.array([0,1,2],'<f4'),'SCALAR',5126);s['output']=ac(np.array([[0,0,0,1],[0,np.sin(.4),0,np.cos(.4)],[0,0,0,1]],'<f4'),'VEC4',5126)
    im=np.zeros((4,4,3),np.uint8);im[:2,:,2]=255;im[2:,:,0]=255;ok,raw=cv.imencode('.png',im);assert ok;doc['images']=[{'bufferView':buf(raw.tobytes()),'mimeType':'image/png'}]
    b=b''.join(parts);doc['buffers']=[{'byteLength':len(b)}];j=json.dumps(doc).encode();j+=b' '*(-len(j)%4);b+=b'\0'*(-len(b)%4);path.write_bytes(struct.pack('<4sII',b'glTF',2,28+len(j)+len(b))+struct.pack('<I4s',len(j),b'JSON')+j+struct.pack('<I4s',len(b),b'BIN\0')+b)

def item(p):return dict(path=p.name,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),license='original-test',provenance='local synthetic fixture')

class R5Tests(unittest.TestCase):
 def test_constant_environment(self):
    e=Environment(np.full((32,64,3),2.,np.float32));n=np.eye(3);self.assertTrue(np.allclose(e.diffuse(n),2.,atol=.008));self.assertTrue(np.allclose(e.reflection(n,np.array([0,.5,1.])),2.))
 def test_directional_environment(self):
    a=np.zeros((32,64,3),np.float32);a[:16,:,0]=4;e=Environment(a);n=np.array([[0,1,0],[0,-1,0]],float);self.assertGreater(e.diffuse(n)[0,0],e.diffuse(n)[1,0]);self.assertGreater(e.reflection(n,np.zeros(2))[0,0],e.reflection(n,np.zeros(2))[1,0])
 def test_environment_roughness(self):
    a=np.zeros((32,64,3),np.float32);a[14:18,30:34]=10;e=Environment(a);n=np.array([[1.,0,0],[1.,0,0]]);r=e.reflection(n,np.array([0.,1.]));self.assertGreater(r[0,0],r[1,0])
 def test_hdr_validation(self):
    with self.assertRaises(ValueError):Environment(np.full((4,4,3),-1))
    with self.assertRaises(ValueError):Environment(np.full((4,4,3),1),strength=-1)
 def test_hdr_render(self):
    bg=np.zeros((64,96,3),np.uint8);e=Environment(np.full((16,32,3),2.));s=PBRScene(96,64,50,environment=e,tone_map=True);s.add([[-1,-1,3],[1,-1,3],[0,1,3]],[[0,1,2]],Material(metallic=1));out,z=s.render(bg);self.assertGreater(out.sum(),0);self.assertLess(out.max(),255)
 def test_texture_import_and_multiple_primitives(self):
    with tempfile.TemporaryDirectory() as d:
        f=Path(d)/'a.glb';fixture(f);g=GLBPBR(f);p=g.surfaces(0,0);self.assertEqual(len(p),2);self.assertEqual(p[0][2].metallic,.7);self.assertEqual(p[0][2].base_texture[0,0,0],1);self.assertEqual(p[0][3][0,1],1);self.assertIs(p[0][2],g.material(0))
 def test_skinned_normals(self):
    with tempfile.TemporaryDirectory() as d:
        f=Path(d)/'a.glb';fixture(f);g=GLBPBR(f);a=g.surface(0,0);b=g.surface(0,1);self.assertFalse(np.allclose(a[0],b[0]));self.assertTrue(np.allclose(b[4][0],[-np.sin(.8),0,-np.cos(.8)],atol=1e-6));self.assertTrue(np.allclose(np.linalg.norm(b[4],axis=1),1));self.assertTrue(np.allclose(a[0],g.surface(0,2)[0]))
 def test_fail_closed_alpha(self):
    with tempfile.TemporaryDirectory() as d:
        f=Path(d)/'a.glb';fixture(f,alpha='INVALID');g=GLBPBR(f)
        with self.assertRaises(ValueError):g.surface(0,0)
 def test_fail_closed_sampler(self):
    with tempfile.TemporaryDirectory() as d:
        f=Path(d)/'a.glb';fixture(f,wrap=99999);g=GLBPBR(f)
        with self.assertRaises(ValueError):g.surface(0,0)
 def test_plate_animated_pbr_hdr(self):
    with tempfile.TemporaryDirectory() as d:
        r=Path(d);f=r/'a.glb';fixture(f,front=True);bg=r/'plate.png';hdr=r/'env.hdr';cv.imwrite(str(bg),np.zeros((96,128,3),np.uint8));cv.imwrite(str(hdr),np.full((16,32,3),1.5,np.float32));recipe=r/'r.json';recipe.write_text(json.dumps({'plate':item(bg),'environment':{'asset':item(hdr)},'tone_map':True,'layers':[{'mode':'animated_glb','asset':item(f),'node':0,'clip_seconds':2,'position':[0,0,0],'focal':70,'shared_depth':True,'pbr':True}]}));s=PlateScene(recipe,128,96,2);a=s.frame(0);b=s.frame(1);self.assertGreater(a.sum(),0);self.assertFalse(np.array_equal(a,b));self.assertTrue(np.array_equal(a,s.frame(2)))
 def test_cubic_translation(self):
    from gltf_motion import GLBMotion
    g=GLBMotion.__new__(GLBMotion);g.nodes=[{}];g.parents={};g.animations=[{'samplers':[{'input':0,'output':1,'interpolation':'CUBICSPLINE'}],'channels':[{'sampler':0,'target':{'node':0,'path':'translation'}}]}];g.doc={'animations':g.animations,'accessors':[{'type':'SCALAR','componentType':5126},{'type':'VEC3','componentType':5126}]}
    g.accessor=lambda i:np.array([[0],[2]]) if i==0 else np.array([[0,0,0],[0,0,0],[2,0,0],[0,0,0],[2,0,0],[0,0,0]],float)
    self.assertAlmostEqual(g.pose(1)[0,0,3],1.5);self.assertEqual(g.pose(2)[0,0,3],2)
 def test_cubic_quaternion(self):
    from gltf_motion import GLBMotion
    g=GLBMotion.__new__(GLBMotion);g.nodes=[{}];g.parents={};g.animations=[{'samplers':[{'input':0,'output':1,'interpolation':'CUBICSPLINE'}],'channels':[{'sampler':0,'target':{'node':0,'path':'rotation'}}]}];g.doc={'animations':g.animations,'accessors':[{'type':'SCALAR','componentType':5126},{'type':'VEC4','componentType':5126}]}
    g.accessor=lambda i:np.array([[0],[2]]) if i==0 else np.array([[0,0,0,0],[0,0,0,1],[0,0,0,0],[0,0,0,0],[0,0,1,0],[0,0,0,0]],float)
    self.assertTrue(np.allclose(g.pose(1)[0,:3,:3],[[0,-1,0],[1,0,0],[0,0,1]],atol=1e-8))
if __name__=='__main__':unittest.main()
