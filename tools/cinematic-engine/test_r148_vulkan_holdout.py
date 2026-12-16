import unittest
import numpy as np
from vulkan_holdout import mask_payload, holdout_requirements, extend_holdout_shader, ambient_shader

SHADOW = '@group(1) @binding(0) var shadow_map: texture_depth_2d;'
RETURN = ' var o:Targets;o.color=vec4<f32>(rgb,select(1.0,opacity,i.extra.y< -1.5));o.depth=i.pos.z;return o;'
BASE = '   rgb=((diffuse+spec)*nl*visibility*2.5+0.12*base*(1.0-0.65*metal)*ao+emission+ibl)*i.factors.w;'
COAT = '   let base_lit=(diffuse+spec)*nl*visibility*2.5+0.12*base*(1.0-0.65*metal)*ao+emission+ibl;'


class HoldoutTests(unittest.TestCase):
    def test_exact_threshold(self):
        q = np.array([[0, .4999, .5, 1]], dtype=np.float64)
        a = mask_payload(q, 4, 1)
        np.testing.assert_array_equal(a, [[0, 0, 1, 1]])
        self.assertEqual(a.dtype, np.uint8)
        self.assertTrue(a.flags.c_contiguous)

    def test_default_and_shape(self):
        np.testing.assert_array_equal(mask_payload(None, 3840, 2160), [[0]])
        for q in (np.zeros((2, 1)), np.array([[np.nan]]), np.array([[-.1]]), np.array([[1.1]]), np.array([['0']])):
            with self.subTest(q=q), self.assertRaises(ValueError):
                mask_payload(q, 1, 1)
        with self.assertRaises(ValueError):
            mask_payload(None, 3841, 2160)

    def test_budget_contract(self):
        base = {'max-bindings-per-bind-group': 18, 'max-sampled-textures-per-shader-stage': 10, 'max-samplers-per-shader-stage': 9}
        p = holdout_requirements(base)
        self.assertEqual(p['max-bindings-per-bind-group'], 25)
        self.assertEqual(p['max-sampled-textures-per-shader-stage'], 11)
        self.assertEqual(p['max-samplers-per-shader-stage'], 9)
        self.assertEqual(base['max-bindings-per-bind-group'], 18)

    def test_shader_mask_precedes_return(self):
        s = extend_holdout_shader(SHADOW+'\n'+RETURN)
        self.assertIn('texture_2d<u32>', s)
        self.assertIn('textureLoad(holdout_tex,hp,0).r!=0u {discard;}', s)
        self.assertLess(s.index('discard;'), s.index('return o;'))
        self.assertIn('i.clip.xy', s)
        with self.assertRaises(ValueError):
            extend_holdout_shader(s)
        with self.assertRaises(ValueError):
            extend_holdout_shader(RETURN)

    def test_ambient_plain_and_coat(self):
        for source in (BASE, COAT):
            s = ambient_shader(source)
            self.assertIn('env.coeff[0].w>0.5', s)
            self.assertNotIn('+emission+ibl', s)
            self.assertIn('+emission+ambient', s)
            with self.assertRaises(ValueError):
                ambient_shader(s)
        with self.assertRaises(ValueError):
            ambient_shader(BASE+COAT)

    def test_combined_shader(self):
        for source in (BASE, COAT):
            s = extend_holdout_shader(ambient_shader(SHADOW+'\n'+source+'\n'+RETURN))
            self.assertIn('holdout_tex', s)
            self.assertIn('env.coeff[0].w>0.5', s)


if __name__ == '__main__':
    unittest.main()
