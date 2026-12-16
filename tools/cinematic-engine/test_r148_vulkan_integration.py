"""Host-side integration regression, without allocating a GPU device."""
import unittest
import numpy as np
from environment import Environment
from pbr_scene import Material, PBRScene
from vulkan_composite import SHADER, batches, environment_payload
from vulkan_clearcoat import extend_shader
from vulkan_spatial_coat import extend_spatial_shader
from vulkan_holdout import ambient_shader, extend_holdout_shader


class R148Integration(unittest.TestCase):
    def test_shader_variants(self):
        for source in (SHADER, extend_shader(SHADER), extend_spatial_shader(SHADER)):
            code = extend_holdout_shader(ambient_shader(source))
            self.assertEqual(code.count('@binding(24)'), 1)
            self.assertIn('env.coeff[0].w>0.5', code)
            self.assertIn('let o=shade(i);', code)

    def test_environment_presence_including_zero_strength(self):
        _, absent = environment_payload(None)
        self.assertEqual(absent[0, 3], 0)
        for strength in (0., .7):
            env = Environment(np.ones((4, 8, 3), np.float32), strength=strength)
            _, present = environment_payload(env)
            self.assertEqual(present[0, 3], 1)
            self.assertAlmostEqual(float(present[9, 2]), strength, places=6)
            np.testing.assert_allclose(present[:9, :3], env.sh, rtol=1e-6, atol=1e-6)

    def test_mixed_masked_and_unmasked_batches(self):
        s = PBRScene(64, 64, 48, shadow_size=32)
        v = [[-1,-1,3],[1,-1,3],[0,1,3]]
        mask = np.zeros((64,64), np.float32)
        mask[:, :32] = .5
        s.add(v, [[0,1,2]], Material(unlit=True), occlusion=mask)
        s.add(v, [[0,1,2]], Material(unlit=True))
        with self.assertRaises(ValueError):
            batches(s, include_specular=True, include_maps=True)
        b, budget = batches(s, include_specular=True, include_maps=True, include_holdout=True)
        np.testing.assert_array_equal(b[0][7], mask >= .5)
        np.testing.assert_array_equal(b[1][7], [[0]])
        self.assertGreaterEqual(budget, sum(x[0].nbytes+x[7].nbytes for x in b))


if __name__ == '__main__':
    unittest.main()
