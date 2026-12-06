import importlib.metadata as md
import tempfile
import unittest
from pathlib import Path
from verify_cpu_profile import read_pins, verify

class CpuProfile(unittest.TestCase):
    def test_exact(self):
        self.assertTrue(verify({"numpy":"2.5.5"}, lambda _: "2.5.5", (3,15))["passed"])
    def test_drift(self):
        self.assertFalse(verify({"numpy":"2.5.5"}, lambda _: "2.4.6", (3,15))["passed"])
    def test_missing(self):
        def missing(name):
            raise md.PackageNotFoundError(name)
        self.assertFalse(verify({"numpy":"2.5.5"}, missing, (3,15))["passed"])
    def test_wrong_python(self):
        self.assertFalse(verify({"numpy":"2.5.5"}, lambda _: "2.5.5", (3,14))["passed"])
    def test_invalid_pins(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"requirements.txt"
            for text in ("", "numpy>=2", "numpy==2\nnumpy==3"):
                p.write_text(text, encoding="utf-8")
                with self.assertRaises(ValueError):
                    read_pins(p)
    def test_pins(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"requirements.txt"
            p.write_text("# comment\nnumpy==2.5.5\n", encoding="utf-8")
            self.assertEqual(read_pins(p), {"numpy":"2.5.5"})
if __name__ == "__main__":
    unittest.main()
