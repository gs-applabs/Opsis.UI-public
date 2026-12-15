import hashlib
import tempfile
import unittest
from pathlib import Path
from ncnn_chain_contract import sequence_profile, verify_manifest_pin


class NCNNChainContractTests(unittest.TestCase):
    def test_full_rife_sr(self):
        self.assertEqual(sequence_profile('rife', 1920, 1080, 1800, 30, 2, True, 'loop', True), (3840, 2160, 3600, 60))
        self.assertEqual(sequence_profile('rife', 960, 540, 900, 30, 2, True, 'loop', True), (1920, 1080, 1800, 60))

    def test_single_stage_full(self):
        self.assertEqual(sequence_profile('realesrgan', 960, 540, 3600, 60, 2, full=True), (1920, 1080, 3600, 60))
        self.assertEqual(sequence_profile('rife', 1920, 1080, 900, 30, end='loop', full=True), (1920, 1080, 1800, 60))

    def test_legacy_and_limits(self):
        self.assertEqual(sequence_profile('rife', 64, 32, 3, 10), (64, 32, 6, 20))
        for args in [('rife', 1920, 1080, 1801, 30), ('realesrgan', 1920, 1080, 3600, 60, 4), ('rife', 64, 32, 60, 31), ('rife', 64, 32, 60, True), ('realesrgan', 64, 32, 60, 30, 2, True)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                sequence_profile(*args)

    def test_production_no_hold(self):
        for args in [('rife', 1920, 1080, 900, 30, 2, False, 'hold', True), ('rife', 1920, 1080, 901, 30, 2, False, 'loop', True), ('rife', 960, 540, 900, 30, 2, False, 'loop', True)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                sequence_profile(*args)

    def test_manifest_pins(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'manifest.json'
            p.write_bytes(b'{}')
            expected = hashlib.sha256(b'{}').hexdigest()
            self.assertEqual(verify_manifest_pin(p, expected, True), expected)
            with self.assertRaises(ValueError):
                verify_manifest_pin(p, required=True)
            p.write_bytes(b'{ }')
            with self.assertRaises(ValueError):
                verify_manifest_pin(p, expected, True)


if __name__ == '__main__':
    unittest.main()
