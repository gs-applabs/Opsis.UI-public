"""Native software Vulkan parity across pipeline variants; explicit test only."""
import unittest
import numpy as np
from pbr_scene import Material
from test_r35_composite import scene,layer
from renderer_dispatch import render_scene
from vulkan_reuse import VulkanSession

class NativePipelineReuse(unittest.TestCase):
    def test_variants(self):
        s=scene()
        layer(s,4,Material(unlit=True,base_color=(0,0,1)))
        layer(s,2,Material(unlit=True,base_color=(1,0,0),alpha_mode='BLEND',opacity=.5))
        bg=np.zeros((64,64,3),np.uint8)
        with VulkanSession('software',cache_mib=4,smart_admission=True,reuse_pipelines=True) as session:
            for clearcoat,mode in ((False,'planar'),(False,'planar'),(True,'planar'),(False,'per-pixel'),(True,'planar')):
                kwargs=dict(transparency=mode,enable_scalar_clearcoat=clearcoat)
                a,z,_=render_scene(s,bg,'vulkan-software',**kwargs)
                b,d,r=render_scene(s,bg,'vulkan-software',session=session,reuse_materials=True,**kwargs)
                np.testing.assert_array_equal(a,b);np.testing.assert_array_equal(z,d)
                self.assertLessEqual(r['pipelineCache']['entries'],24)
            self.assertGreater(session.pipelines.hits,0)
        self.assertFalse(session.pipelines.objects)

if __name__=='__main__':unittest.main()
