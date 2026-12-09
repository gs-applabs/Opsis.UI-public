import unittest
from unittest.mock import patch
import numpy as np
from pbr_scene import Material,PBRScene
from vulkan_raster import vertices,render

def scene():
    s=PBRScene(64,64,40)
    v=[[-1,-1,3],[1,-1,3],[0,1,3]]
    s.add(v,[[0,1,2]],Material(unlit=True,base_color=(1,0,0)))
    return s
class R32VulkanContract(unittest.TestCase):
    def test_vertices(self):
        q=vertices(scene())
        self.assertEqual(q.shape,(3,7));np.testing.assert_allclose(q[:,3],3);np.testing.assert_allclose(q[:,4:],[[1,0,0]]*3)
    def test_reject_lighting(self):
        s=scene();s.meshes[0][2].unlit=False
        with self.assertRaisesRegex(ValueError,"unsupported"):vertices(s)
    def test_reject_blend(self):
        s=scene();s.meshes[0][2].alpha_mode="BLEND"
        with self.assertRaises(ValueError):vertices(s)
    def test_reject_texture(self):
        s=scene();s.meshes[0][2].base_texture=np.ones((2,2,3))
        with self.assertRaises(ValueError):vertices(s)
    def test_cpu_guard(self):
        s=scene()
        with patch.dict("os.environ",{"OPSIS_CPU_ONLY":"1"}):
            with self.assertRaisesRegex(RuntimeError,"forbidden"):render(s,np.zeros((64,64,3),np.uint8),"hardware")
    def test_explicit_selection(self):
        with self.assertRaises(ValueError):render(scene(),np.zeros((64,64,3),np.uint8),"auto")
    def test_vertex_color(self):
        s=scene();s.meshes[0][2].vertex_colors=np.array([[.25,1,1,1]]*3)
        np.testing.assert_allclose(vertices(s)[:,4],.25)
