import sys
import unittest
from unittest.mock import Mock,patch
from renderer_dispatch import render_scene


class DispatchTests(unittest.TestCase):
    def test_default_cpu_unchanged(self):
        s=Mock();s.render.return_value=('frame','depth')
        result=render_scene(s,'background')
        s.render.assert_called_once_with('background')
        self.assertEqual(result[:2],('frame','depth'))
        self.assertEqual(result[2]['backend'],'CPU PBR')

    def test_default_vulkan_unchanged(self):
        module=Mock();module.render_composite.return_value=('frame','depth',{})
        with patch.dict(sys.modules,{'vulkan_composite':module}):
            render_scene('scene','bg','vulkan-software')
        module.render_composite.assert_called_once_with('scene','bg','software',0,transparency='planar',capacity=8)

    def test_candidate_explicit(self):
        module=Mock();module.render_composite.return_value=('frame','depth',{})
        with patch.dict(sys.modules,{'vulkan_composite':module}):
            render_scene('scene','bg','vulkan-software',enable_scalar_clearcoat=True)
        module.render_composite.assert_called_once_with('scene','bg','software',0,transparency='planar',capacity=8,enable_scalar_clearcoat=True)

    def test_cpu_flag_rejected(self):
        with self.assertRaises(ValueError):render_scene(Mock(),'bg',enable_scalar_clearcoat=True)

    def test_bad_flag_rejected(self):
        with self.assertRaises(ValueError):render_scene(Mock(),'bg','vulkan-software',enable_scalar_clearcoat=1)


if __name__=='__main__':unittest.main()
