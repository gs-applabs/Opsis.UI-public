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

if __name__ == "__main__":
    unittest.main()
