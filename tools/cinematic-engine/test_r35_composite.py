import unittest
import numpy as np
from pbr_scene import Material,PBRScene
from vulkan_composite import batches,light_projection
def layer(s,z,mat,x=0,size=1):
    s.add([[x-size,-size,z],[x+size,-size,z],[x+size,size,z],[x-size,size,z]],[[0,1,2],[0,2,3]],mat,[[0,0],[1,0],[1,1],[0,1]])
def scene():
    return PBRScene(64,64,40,light=(1,0,-1),shadow_size=128)
class R35Composite(unittest.TestCase):
    def test_light_bounds(self):
        s=scene();layer(s,4,Material());layer(s,2,Material(),x=2)
        q=light_projection(s)(np.concatenate([x[0] for x in s.meshes]))
        self.assertTrue(np.all(np.abs(q[:,:2])<1));self.assertTrue(np.all((q[:,2]>0)&(q[:,2]<1)))
    def test_blend_sorted(self):
        s=scene();m=Material(alpha_mode="BLEND",opacity=.5)
        layer(s,2,m);layer(s,4,m);layer(s,3,Material())
        b,_=batches(s);self.assertEqual([x[2:] for x in b],[(False,3.),(True,4.),(True,2.)]);self.assertEqual(b[0][0].shape,(6,48))
    def test_intersecting_rejected(self):
        s=scene();m=Material(alpha_mode="BLEND");layer(s,3,m);layer(s,3,m)
        with self.assertRaisesRegex(ValueError,"constant-depth"):batches(s)
    def test_sloped_rejected(self):
        s=scene();layer(s,3,Material(alpha_mode="BLEND"));s.meshes[0][0][0,2]=4
        with self.assertRaises(ValueError):batches(s)
    def test_shadow_budget(self):
        s=scene();s.shadow_size=4096;layer(s,3,Material())
        with self.assertRaisesRegex(ValueError,"shadow map"):batches(s)
