import hashlib,json,tempfile,unittest
from pathlib import Path
import cv2 as cv
import numpy as np
from plate import PlateScene

class OpticalSceneTests(unittest.TestCase):
    def recipe(self,root):
        def asset(name,img):
            p=root/name
            if not cv.imwrite(str(p),img):raise RuntimeError('fixture write failed')
            return {'path':name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),
                    'license':'original-test','provenance':'local synthetic fixture'}
        y,x=np.mgrid[:96,:128]
        bg=np.full((96,128,3),110,np.uint8)
        m=np.zeros((96,128),np.uint8);m[24:72,16:112]=255
        rock=(x-48)**2+(y-48)**2<=36;m[rock]=0
        bottom=np.stack([x,y,(x+y)%128],-1).astype(np.uint8)
        reflection=np.flip(bottom,0).copy()
        mask=asset('water.png',m)
        layers=[
            {'mode':'water_flow','id':'river','profile':'river','flow_path':[[0,.5],[1,.5]],'mask':mask},
            {'mode':'water_optics','water_source':'river','mask':mask,
             'bottom_plate':asset('bed.png',bottom),'reflection_plate':asset('sky.png',reflection)},
            {'mode':'water_obstacles','water_source':'river','mask':mask,
             'obstacles':[{'center':[32/95,24/47],'radius':.06}]}]
        doc={'plate':asset('bg.png',bg),'layers':layers}
        return doc,bg,m
    def test_composed_scene(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);doc,bg,m=self.recipe(root);p=root/'scene.json';p.write_text(json.dumps(doc))
            s=PlateScene(p,128,96,30.)
            a=s.frame(0);b=s.frame(15.)
            self.assertFalse(np.array_equal(a,b))
            np.testing.assert_array_equal(a,s.frame(30.))
            np.testing.assert_array_equal(a[m==0],bg[m==0])
            np.testing.assert_array_equal(b[m==0],bg[m==0])
    def test_missing_source(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);doc,_,_=self.recipe(root);doc['layers']=doc['layers'][1:]
            p=root/'scene.json';p.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError,'preceding named flow'):PlateScene(p,128,96,30.)

if __name__=='__main__':unittest.main()
