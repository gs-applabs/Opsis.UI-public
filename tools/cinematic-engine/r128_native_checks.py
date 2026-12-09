"""Native software Vulkan parity checks, explicit opt-in test."""
import unittest
import numpy as np
from pbr_scene import Material
from test_r35_composite import scene,layer
from renderer_dispatch import render_scene
from vulkan_reuse import VulkanSession

class NativeImmutableCache(unittest.TestCase):
    def test_exact_color_depth_and_changed_resources(self):
        s=scene()
        mat=Material(unlit=True,base_texture=np.full((8,8,3),.65,float))
        layer(s,3,mat,x=0,size=.8)
        with VulkanSession('software',cache_mib=4) as session:
            for i in range(4):
                if i==2:mat.base_texture=np.full((8,8,3),.2,float)
                if i==3:s.meshes[0][0][:,0]+=.15
                bg=np.full((64,64,3),17+i,np.uint8)
                baseline,z0,_=render_scene(s,bg,'vulkan-software')
                result,z1,report=render_scene(s,bg,'vulkan-software',session=session,reuse_materials=True)
                np.testing.assert_array_equal(result,baseline)
                np.testing.assert_array_equal(z1,z0)
                cache=report['crossFrameCache']
                self.assertLessEqual(cache['residentLogicalBytes'],4*1024**2)
                if i>0:self.assertGreater(cache['hits'],0)
                self.assertFalse(report['physicalGPUCertified'])
            self.assertEqual(session.device_requests,1)
        self.assertEqual(session.cache.resident,0)

if __name__=='__main__':unittest.main()
