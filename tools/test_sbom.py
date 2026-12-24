import json
import tempfile
import unittest
from pathlib import Path

import sbom


class SbomTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name) / "package"
        self.folder.mkdir()
        (self.folder / "a.dll").write_bytes(b"one")
        self.write_manifest({"a.dll": sbom.digest(self.folder / "a.dll")})

    def tearDown(self):
        self.temp.cleanup()

    def write_manifest(self, listed):
        (self.folder / "manifest.json").write_text(json.dumps(
            {"designVersion": "0.7.0", "source": "abc", "files": listed, "runs": {"winforms": "1"}}))

    def test_clean_folder_verifies_and_carries_provenance(self):
        bom = sbom.create(self.folder)
        self.assertEqual([], sbom.verify(self.folder, bom))
        self.assertIn({"name": "opsis:source", "value": "abc"}, bom["metadata"]["properties"])

    def test_changed_added_and_removed_files_are_reported(self):
        bom = sbom.create(self.folder)
        (self.folder / "a.dll").write_bytes(b"two")
        (self.folder / "b.dll").write_bytes(b"new")
        (self.folder / "manifest.json").unlink()
        self.assertEqual(["missing: manifest.json", "unexpected: b.dll", "changed: a.dll"], sbom.verify(self.folder, bom))

    def test_a_manifest_that_lies_is_refused(self):
        self.write_manifest({"a.dll": "0" * 64})
        with self.assertRaises(SystemExit):
            sbom.create(self.folder)


if __name__ == "__main__":
    unittest.main()
