"""Explicit software-Vulkan parity test; run separately from CPU contracts."""
import unittest
import numpy as np
from pbr_scene import Material
from test_r35_composite import scene,layer
from renderer_dispatch import render_scene
from vulkan_reuse import VulkanSession

class NativeReuse(unittest.TestCase):
    def test_device_and_material_reuse_exact_color_and_depth(self):
        s=scene()
        tex=np.full((8,8,3),.65,float)
        for x in (-1.,1.):
            layer(s,3,Material(unlit=True,base_texture=tex.copy()),x=x,size=.8)
        with VulkanSession('software') as session:
            for i in range(3):
                bg=np.full((64,64,3),17+i,np.uint8)
                if i==2:s.meshes[0][2].base_texture=np.full((8,8,3),.2,float)
                baseline,z0,_=render_scene(s,bg,'vulkan-software')
                result,z1,report=render_scene(s,bg,'vulkan-software',session=session,reuse_materials=True)
                np.testing.assert_array_equal(result,baseline)
                np.testing.assert_array_equal(z1,z0)
                self.assertEqual(report['sessionDeviceRequests'],1)
                self.assertLess(report['materialReuse']['textureCreates'],report['materialReuse']['textureRequests'])
                self.assertGreater(report['materialReuse']['avoidedMaterialUploadBytes'],0)
                self.assertFalse(report['physicalGPUCertified'])
        self.assertEqual(session.device_requests,1)

if __name__=='__main__':unittest.main()
