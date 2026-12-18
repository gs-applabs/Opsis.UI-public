import unittest
import numpy as np
from gltf_motion import GLBMotion
from waves import WaveField

class R7(unittest.TestCase):
 def model(self,method='LINEAR'):
    g=GLBMotion.__new__(GLBMotion);g.nodes=[{'mesh':0,'translation':[0,0,3]}];g.parents={};g.doc={'meshes':[{'weights':[.25,.5],'primitives':[{'attributes':{'POSITION':0,'NORMAL':1},'targets':[{'POSITION':2,'NORMAL':3},{'POSITION':4}]}]}]};g.animations=[{'samplers':[{'input':5,'output':6,'interpolation':method}],'channels':[{'sampler':0,'target':{'node':0,'path':'weights'}}]}]
    g.doc['animations']=g.animations;g.doc['accessors']=[{'type':'VEC3','componentType':5126} for _ in range(5)]+[{'type':'SCALAR','componentType':5126},{'type':'SCALAR','componentType':5126}]
    data=[np.array([[0,0,0],[1,0,0],[0,1,0]]),np.tile([0,0,1],(3,1)),np.tile([0,0,2],(3,1)),np.tile([0,1,0],(3,1)),np.tile([1,0,0],(3,1)),np.array([[0],[2]]),np.array([[0],[1],[1],[0]])];
    if method=='CUBICSPLINE':data[-1]=np.array([0,0,0,1,0,0,0,0,1,0,0,0]).reshape(-1,1)
    g.accessor=lambda i:data[i];return g
 def test_linear_weights(self):
    g=self.model();np.testing.assert_allclose(g.morph_weights(0,1),[.5,.5]);np.testing.assert_allclose(g.primitive(0,1)[0][0],[.5,0,4])
 def test_step_weights(self):np.testing.assert_allclose(self.model('STEP').morph_weights(0,1),[0,1])
 def test_cubic_weights(self):np.testing.assert_allclose(self.model('CUBICSPLINE').morph_weights(0,1),[.5,.5])
 def test_default_weights(self):
    g=self.model();g.animations=[];np.testing.assert_allclose(g.morph_weights(0,0),[.25,.5]);g.nodes[0]['weights']=[1,0];np.testing.assert_allclose(g.primitive(0,0)[0][0],[0,0,5])
 def test_normal_deltas(self):np.testing.assert_allclose(self.model().morphed_attribute(0,1,0,0,'NORMAL')[0],[0,.5,1])
 def test_bad_weights(self):
    g=self.model();g.nodes[0]['weights']=[1]
    with self.assertRaises(ValueError):g.morph_weights(0,0)
 def test_periodic_wave(self):
    f=WaveField();x,z=np.meshgrid(np.arange(5),np.arange(6));a=f.sample(x,z,0);b=f.sample(x,z,30);[np.testing.assert_allclose(p,q) for p,q in zip(a,b)]
 def test_wave_normal(self):
    f=WaveField();h,n,v=f.sample(2.,3.,1.);self.assertAlmostEqual(np.linalg.norm(n),1);eps=1e-5;dx=(f.sample(2+eps,3,1)[0]-f.sample(2-eps,3,1)[0])/(2*eps);self.assertAlmostEqual(-n[0]/n[1],dx,places=6)
 def test_wave_mesh(self):
    f=WaveField();v,faces,n=f.mesh(1,8,7);self.assertEqual(v.shape,(56,3));self.assertEqual(faces.shape,(84,3));self.assertTrue(np.all(np.cross(v[faces[:,1]]-v[faces[:,0]],v[faces[:,2]]-v[faces[:,0]])[:,1]>0));self.assertLessEqual(np.abs(v[:,1]).max(),.25)
 def test_wave_time_derivative(self):
    f=WaveField();h,n,v=f.sample(2.,3.,1.);eps=1e-5;dv=(f.sample(2,3,1+eps)[0]-f.sample(2,3,1-eps)[0])/(2*eps);self.assertAlmostEqual(v,dv,places=6)
 def test_wave_plate(self):
    import tempfile,json,cv2 as cv
    from pathlib import Path
    from test_r5 import item
    from plate import PlateScene
    with tempfile.TemporaryDirectory() as d:
        r=Path(d);bg=r/'plate.png';cv.imwrite(str(bg),np.zeros((96,128,3),np.uint8));recipe=r/'r.json';recipe.write_text(json.dumps({'plate':item(bg),'layers':[{'mode':'wave_mesh','shared_depth':True,'pbr':{'base_color':[.1,.3,.5],'roughness':.3},'waves':{'width':3,'length':3,'amplitude':.15},'nx':12,'nz':10,'position':[1.5,.4,3],'focal':75}]}));scene=PlateScene(recipe,128,96,3);a,b=scene.frame(0),scene.frame(1);self.assertGreater(a.sum(),0);self.assertFalse(np.array_equal(a,b));np.testing.assert_array_equal(a,scene.frame(3))
if __name__=='__main__':unittest.main()
