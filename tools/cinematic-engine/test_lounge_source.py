"""R194 lounge source regression; no production rights or visual approval."""
import hashlib
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image

from make_lounge_source import make, RAIN_PANES
from plate import PlateScene


class LoungeSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.recipe = make(Path(cls.tmp.name) / 'source', 'fhd')
        cls.spec = json.loads(cls.recipe.read_text(encoding='utf-8'))
        cls.scene = PlateScene(cls.recipe, 480, 270, 30)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_panes_preserve_mask_coverage_and_particle_budget(self):
        rain = self.spec['layers'][:-1]
        self.assertEqual(len(rain), 3)
        masks = []
        for layer in rain:
            ref = layer['mask']
            path = self.recipe.parent / ref['path']
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), ref['sha256'])
            with Image.open(path) as image:
                masks.append(np.asarray(image).copy() > 0)
        expected = np.zeros((1080, 1920), bool)
        for left, right, *_ in RAIN_PANES:
            expected[round(.102*1079):round(.542*1079)+1,
                     round(left*1919):round(right*1919)+1] = True
        count = np.sum(masks, axis=0)
        self.assertEqual(int(count.max()), 1)
        np.testing.assert_array_equal(count > 0, expected)
        self.assertEqual(sum(layer['phenomenon']['count'] for layer in rain), 640)

    def test_authored_common_period_is_full_clip(self):
        settings = [layer['phenomenon'] for layer in self.spec['layers'][:-1]]
        self.assertEqual([x['cycles'] for x in settings], [3, 4, 5])
        self.assertEqual(math.gcd(*(x['cycles'] for x in settings)), 1)
        self.assertEqual(len({x['seed'] for x in settings}), 3)
        self.assertFalse(self.spec['approved'])
        self.assertFalse(self.spec['installerEligible'])

    def test_actual_rain_panes_do_not_all_repeat_at_old_period(self):
        layers = self.scene.layers[:3]
        with self.scene.render_session():
            first = self.scene.frame(1.1)
            later = self.scene.frame(8.6)
            # Old 7.5 s period repeats the middle pane alone; the other two move.
            for index in (0, 2):
                x, y, w, h = layers[index]['roi']
                self.assertFalse(np.array_equal(first[y:y+h, x:x+w], later[y:y+h, x:x+w]))
            np.testing.assert_array_equal(self.scene.frame(0), self.scene.frame(30))


if __name__ == '__main__':
    unittest.main()
