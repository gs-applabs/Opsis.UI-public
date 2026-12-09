import unittest,tempfile,json,struct
from pathlib import Path
import numpy as np
from mechanical import MechanicalR2,gear_outline,mesh_phase
from materials import normal_map,ReliefSprite
from gltf_motion import GLBMotion,slerp
class R2Tests(unittest.TestCase):
 def test_teeth_dimensions(self):
  for n in [24,36,48]:
   p=gear_outline(n,2);r=np.linalg.norm(p,axis=1);self.assertAlmostEqual(r.max(),n+2,places=4);self.assertAlmostEqual(r.min(),n-2.5,places=4)
 def test_mesh_ratios_and_phase(self):
  s=MechanicalR2(640,360,30)
  for i in range(3):
   v=s.centers[i+1]-s.centers[i];a=np.arctan2(v[1],v[0]);self.assertAlmostEqual(np.linalg.norm(v),s.module*(s.zs[i]+s.zs[i+1])/2);self.assertEqual(s.zs[i]*s.turns[i]+s.zs[i+1]*s.turns[i+1],0)
   for t in (0,.1,1,5,17):
    u=2*np.pi*t/30;ph=s.zs[i]*(a-s.offsets[i]-s.turns[i]*u)+s.zs[i+1]*(a+np.pi-s.offsets[i+1]-s.turns[i+1]*u);self.assertAlmostEqual(np.cos(ph),-1,places=9)
  for i in range(4):
   for j in range(i+2,4):self.assertGreater(np.linalg.norm(s.centers[i]-s.centers[j]),s.module*((s.zs[i]+s.zs[j])/2+2))
 def test_normal_map(self):
  n=normal_map(np.tile(np.arange(20,dtype=np.float32),(20,1)));self.assertAlmostEqual(float(np.linalg.norm(n[10,10])),1,places=5);self.assertLess(n[10,10,0],0)
 def test_quat(self):
  q=slerp([0,0,0,1],[0,0,1,0],.5);self.assertTrue(np.allclose(q,[0,0,2**-.5,2**-.5]))
 def test_glb_skin_animation(self):
  # One triangle skinned to one joint with a translation animation, known expected output.
  doc={'asset':{'version':'2.0'},'nodes':[{'mesh':0,'skin':0},{'translation':[0,0,3]}],'meshes':[{'primitives':[{'attributes':{}}]}],'skins':[{'joints':[1]}],'animations':[{'samplers':[{}],'channels':[{'sampler':0,'target':{'node':1,'path':'translation'}}]}],'bufferViews':[],'accessors':[]};parts=[]
  def accessor(a,typ,component):
   raw=a.tobytes();offset=sum(map(len,parts));i=len(doc['accessors']);doc['bufferViews'].append({'buffer':0,'byteOffset':offset,'byteLength':len(raw)});doc['accessors'].append({'bufferView':i,'componentType':component,'count':len(a),'type':typ});parts.append(raw);return i
  p=doc['meshes'][0]['primitives'][0]['attributes'];p['POSITION']=accessor(np.array([[0,0,0],[1,0,0],[0,1,0]],'<f4'),'VEC3',5126);p['JOINTS_0']=accessor(np.zeros((3,4),'<u2'),'VEC4',5123);p['WEIGHTS_0']=accessor(np.tile(np.array([1,0,0,0],'<f4'),(3,1)),'VEC4',5126);s=doc['animations'][0]['samplers'][0];s['input']=accessor(np.array([0,2],'<f4'),'SCALAR',5126);s['output']=accessor(np.array([[0,0,3],[2,0,3]],'<f4'),'VEC3',5126);b=b''.join(parts);doc['buffers']=[{'byteLength':len(b)}];j=json.dumps(doc).encode();j+=b' '*(-len(j)%4);b+=b'\0'*(-len(b)%4);raw=struct.pack('<4sII',b'glTF',2,12+8+len(j)+8+len(b))+struct.pack('<I4s',len(j),b'JSON')+j+struct.pack('<I4s',len(b),b'BIN\0')+b
  with tempfile.TemporaryDirectory() as d:
   f=Path(d)/'fixture.glb';f.write_bytes(raw);g=GLBMotion(f);v,faces=g.primitive(0,1);self.assertTrue(np.allclose(v,[[1,0,3],[2,0,3],[1,1,3]]));self.assertEqual(faces.tolist(),[[0,1,2]])
   import cv2,hashlib
   from plate import PlateScene
   root=Path(d);im=root/'plate.png';cv2.imwrite(str(im),np.zeros((96,128,3),np.uint8))
   def item(q):return {'path':q.name,'sha256':hashlib.sha256(q.read_bytes()).hexdigest(),'license':'original-test','provenance':'local fixture'}
   recipe=root/'recipe.json';recipe.write_text(json.dumps({'plate':item(im),'layers':[{'mode':'animated_glb','asset':item(f),'node':0,'clip_seconds':2,'position':[-.5,-.5,0],'focal':70}]}));scene=PlateScene(recipe,128,96,2)
   self.assertTrue(np.array_equal(scene.frame(0),scene.frame(2)));self.assertGreater(scene.frame(0).sum(),0);self.assertFalse(np.array_equal(scene.frame(0),scene.frame(1)))
 def test_rejected_not_active(self):
  from scenes import SCENES
  self.assertEqual(list(SCENES),['14-mechanical-time-r2'])
if __name__=='__main__':unittest.main(verbosity=2)
