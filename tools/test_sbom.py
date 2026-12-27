import json
import tempfile
import unittest
import zipfile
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


    def test_missing_manifest_member_refused_without_archive(self):
        self.write_manifest({"a.dll": sbom.digest(self.folder / "a.dll"), "missing.css": "0" * 64})
        with self.assertRaises(SystemExit):
            sbom.create(self.folder)

    def test_exact_unified_archive_covers_missing_design_member(self):
        design = b"example design"
        import hashlib
        manifest = {"version": "0.7.0", "files": {
            "a.dll": sbom.digest(self.folder / "a.dll"),
            "design/a.css": hashlib.sha256(design).hexdigest()}}
        raw = json.dumps(manifest).encode()
        (self.folder / "manifest.json").write_bytes(raw)
        target = self.folder / "Opsis.UI-unified-0.7.0-development.zip"
        def write_zip(content):
            with zipfile.ZipFile(target, "w") as archive:
                archive.writestr("a.dll", b"one")
                archive.writestr("design/a.css", content)
                archive.writestr("manifest.json", raw)
        write_zip(design)
        self.assertEqual([], sbom.verify(self.folder, sbom.create(self.folder)))
        write_zip(b"tampered")
        with self.assertRaises(SystemExit):
            sbom.create(self.folder)

    def test_duplicate_sbom_components_are_refused(self):
        bom = sbom.create(self.folder)
        bom["components"].append(bom["components"][0])
        with self.assertRaises(SystemExit):
            sbom.verify(self.folder, bom)

    def test_manifest_path_traversal_refused(self):
        self.write_manifest({"../outside": "0" * 64})
        with self.assertRaises(SystemExit):
            sbom.create(self.folder)


if __name__ == "__main__":
    unittest.main()
