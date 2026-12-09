import unittest
from display_quality import playback_plan

class DisplayQualityTests(unittest.TestCase):
    sizes = [(1920, 1080), (3840, 2160)]
    def test_small_screen(self):
        p = playback_plan((1280, 720), self.sizes)
        self.assertEqual(p['sourceSize'], (1920, 1080))
        self.assertEqual(p['viewportSize'], (1280, 720))
    def test_full_hd(self):
        self.assertEqual(playback_plan((1920, 1080), self.sizes)['sourceSize'], self.sizes[0])
    def test_qhd(self):
        self.assertEqual(playback_plan((2560, 1440), self.sizes)['sourceSize'], self.sizes[1])
    def test_ultrawide(self):
        self.assertEqual(playback_plan((3440, 1440), self.sizes)['viewportSize'], (2560, 1440))
    def test_portrait(self):
        self.assertEqual(playback_plan((1080, 1920), self.sizes)['viewportSize'], (1080, 607))
    def test_low_power(self):
        p = playback_plan((3840, 2160), self.sizes, True)
        self.assertEqual(p['sourceSize'], self.sizes[0]); self.assertTrue(p['upscaleNeeded'])
    def test_missing_4k(self):
        self.assertTrue(playback_plan((3840, 2160), self.sizes[:1])['upscaleNeeded'])
    def test_8k(self):
        self.assertTrue(playback_plan((7680, 4320), self.sizes)['upscaleNeeded'])
    def test_invalid(self):
        for display, sizes in [((0, 1080), self.sizes), ((True, 1080), self.sizes), ((1920, 1080), []), ((1920, 1080), [(1280, 720)])]:
            with self.subTest(display=display,sizes=sizes), self.assertRaises(ValueError):
                playback_plan(display,sizes)

if __name__ == '__main__': unittest.main()
