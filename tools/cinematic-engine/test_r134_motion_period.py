"""Real NumPy/OpenCV confirmation that two-phase advection repeats every half declared cycle."""
import unittest
import numpy as np
from motion_fields import MotionField
from temporal_verify import motion_field_period

class RealMotionPeriodTests(unittest.TestCase):
    def test_second_half_cycle_repeats_first(self):
        plate = np.random.default_rng(42).integers(0, 256, (96, 128, 3), dtype=np.uint8)
        mask = np.zeros((96, 128), np.float32); mask[10:80, 10:110] = 1
        flow = np.zeros((96, 128, 2), np.float32); flow[..., 0] = 6; flow[..., 1] = 2
        field = MotionField(plate, mask, flow, 1800)
        for i in (0, 37, 225, 450, 899):
            difference = np.abs(field.frame(i).astype(np.int16) - field.frame(i + 900).astype(np.int16))
            self.assertLessEqual(int(difference.max()), 1)
        self.assertFalse(np.array_equal(field.frame(0), field.frame(450)))
        spec = dict(layers=[dict(mode="motion_fields", cycles=1), dict(mode="motion_fields", cycles=3)])
        self.assertEqual(motion_field_period(spec, 30)["wholeRecipeUniqueSeconds"], 15)

    def make(self, **kw):
        plate = np.random.default_rng(7).integers(0, 256, (96, 128, 3), dtype=np.uint8)
        mask = np.zeros((96, 128), np.float32); mask[10:80, 10:110] = 1
        flow = np.zeros((96, 128, 2), np.float32); flow[..., 0] = 6; flow[..., 1] = 2
        return MotionField(plate, mask, flow, 1800, **kw)

    def test_second_half_scale_gives_full_cycle_period(self):
        field = self.make(second_half_scale=0.6)
        for i in (37, 225, 449):
            self.assertGreater(int(np.abs(field.frame(i).astype(np.int16) - field.frame(i + 900).astype(np.int16)).max()), 8)
        # seams stay seamless: loop wrap and the half-cycle junction are continuous with their neighbours
        step = lambda a, b: float(np.abs(field.frame(a).astype(np.int16) - field.frame(b).astype(np.int16)).mean())
        typical = step(100, 101)
        self.assertLess(step(1799, 0), typical * 1.5 + 0.1)
        self.assertLess(step(899, 900), typical * 1.5 + 0.1)
        self.assertLess(step(900, 901), typical * 1.5 + 0.1)
        self.assertTrue(np.array_equal(field.frame(0), field.frame(1800 - 1800)))
        # first half identical to legacy behaviour
        legacy = self.make()
        for i in (0, 100, 449, 899):
            self.assertTrue(np.array_equal(field.frame(i), legacy.frame(i)))

    def test_invalid_scale_rejected(self):
        for bad in (0, -1, 1.5, float("nan"), "x"):
            with self.assertRaises(ValueError):
                self.make(second_half_scale=bad)

    def test_declared_period_with_scale(self):
        new = dict(mode="motion_fields", cycles=1, second_half_scale=0.6)
        self.assertEqual(motion_field_period(dict(layers=[new]), 30)["wholeRecipeUniqueSeconds"], 30)
        legacy = dict(mode="motion_fields", cycles=3)
        self.assertEqual(motion_field_period(dict(layers=[new, legacy]), 30)["wholeRecipeUniqueSeconds"], 30)
        two = dict(mode="motion_fields", cycles=2, second_half_scale=0.6)
        self.assertEqual(motion_field_period(dict(layers=[two, legacy]), 30)["wholeRecipeUniqueSeconds"], 15)

if __name__ == "__main__":
    unittest.main()
