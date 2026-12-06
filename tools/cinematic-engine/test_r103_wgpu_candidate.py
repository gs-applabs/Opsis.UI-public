"""R103 WGPU API and synthetic software-only rendering candidate."""
import importlib.metadata as md
import json
import os
import unittest
os.environ['OPSIS_CPU_ONLY']='1'

class WgpuCandidate(unittest.TestCase):
    def test_api_surface(self):
        import wgpu
        self.assertEqual(md.version('wgpu'),'0.33.0')
        for cls,methods in ((wgpu.GPU,('enumerate_adapters_sync',)),
                            (wgpu.GPUAdapter,('request_device_sync',)),
                            (wgpu.GPUDevice,('create_texture','create_render_pipeline','create_buffer_with_data','destroy')),
                            (wgpu.GPUQueue,('read_texture','submit'))):
            for method in methods:self.assertTrue(callable(getattr(cls,method,None)),method)
    def test_hardware_rejected(self):
        import numpy as np
        from test_r32_vulkan import scene
        from vulkan_raster import render
        with self.assertRaisesRegex(RuntimeError,'forbidden'):
            render(scene(),np.zeros((64,64,3),np.uint8),'hardware')

if __name__=='__main__':unittest.main(verbosity=2)
