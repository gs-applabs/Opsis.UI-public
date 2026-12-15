import json,tempfile,unittest,hashlib
from pathlib import Path
import cv2 as cv
import numpy as np
from plate import PlateScene

class WaterSceneTests(unittest.TestCase):
    def setup_recipe(self,root):
        def asset(name,image):
            p=root/name
            if not cv.imwrite(str(p),image):raise RuntimeError('fixture write failed')
            return {'path':name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),
                    'license':'original-test','provenance':'local synthetic fixture'}
        bg=np.full((96,128,3),90,np.uint8)
        water=np.zeros((96,128),np.uint8);water[10:82,50:78]=255
        spray=np.zeros_like(water);spray[40:82,25:103]=255
        ripple=np.zeros_like(water);ripple[74:94,18:110]=255
        occlusion=np.zeros_like(water);occlusion[:,60:64]=255
        occ=asset('occlusion.png',occlusion)
        layers=[
            {'mode':'water_flow','id':'fall','profile':'waterfall','flow_path':[[.5,0],[.5,1]],
             'mask':asset('water.png',water),'occlusion':occ},
            {'mode':'water_spray','water_source':'fall','origin':[.5,.8],
             'mask':asset('spray.png',spray),'occlusion':occ,'count':384},
            {'mode':'water_impact_ripples','water_source':'fall','origin':[.5,.5],
             'mask':asset('ripple.png',ripple),'occlusion':occ}]
        return {'plate':asset('bg.png',bg),'layers':layers},bg
    def test_scene(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);doc,bg=self.setup_recipe(root);recipe=root/'scene.json';recipe.write_text(json.dumps(doc))
            s=PlateScene(recipe,128,96,4.)
            a=s.frame(0);b=s.frame(2.)
            self.assertFalse(np.array_equal(a,b))
            np.testing.assert_array_equal(a,s.frame(4.))
            np.testing.assert_array_equal(a[:,60:64],bg[:,60:64])
            np.testing.assert_array_equal(b[:,60:64],bg[:,60:64])
            np.testing.assert_array_equal(a[:5],bg[:5])
    def test_missing_source(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);doc,_=self.setup_recipe(root);doc['layers']=doc['layers'][1:]
            recipe=root/'scene.json';recipe.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError,'preceding named flow'):PlateScene(recipe,128,96,4.)

if __name__=='__main__':unittest.main()
