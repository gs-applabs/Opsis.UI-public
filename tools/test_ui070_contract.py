"""Regression tests for the unified product version and exact design bytes."""
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from ui_version import ROOT, ABIS, version

class UnifiedVersionTests(unittest.TestCase):
    def test_project_contract(self):
        self.assertEqual(version(), "0.7.0")
        self.assertEqual(ABIS["Opsis.UI.Wpf"], "0.6.1.0")

    def test_generated_design_bytes(self):
        outputs = runpy.run_path(str(ROOT / "tools/export-ui6-tokens.py"))["outputs"]()
        self.assertEqual(len(outputs), 10)
        for path, content in outputs.items():
            self.assertEqual(path.read_bytes(), content.encode("utf-8"), str(path))
        manifest = json.loads((ROOT / "design/opsis-ui6-manifest.json").read_bytes())
        self.assertEqual(manifest["designVersion"], version())
        self.assertEqual(len(manifest["files"]), 9)
        for path, digest in manifest["files"].items():
            self.assertEqual(hashlib.sha256((ROOT / path).read_bytes()).hexdigest(), digest)
        self.assertEqual(json.loads((ROOT / "design/opsis-ui6-tokens.json").read_bytes())["designVersion"], version())

    def test_css_density_uses_existing_semantic_tokens(self):
        css = (ROOT / "design/opsis-ui6.css").read_text(encoding="utf-8")
        owner = (ROOT / "src/Opsis.UI/Layouts.cs").read_text(encoding="utf-8")
        for token in ("space-s", "space-m", "space-l", "control-height", "text-scale"):
            self.assertIn("--opsis-" + token + ":", owner)
            self.assertIn("var(--opsis-" + token + ",", css)
        self.assertIn("min-block-size: var(--opsis-control-height, auto)", css)
        self.assertIn(".opsis-ui6-reading-text { font-size:", css)
        self.assertIn("@media (forced-colors: active)", css)
        self.assertIn("@media (prefers-reduced-motion: reduce)", css)

    def test_reject_stale_product_and_changed_abi(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "Directory.Build.props").write_bytes((ROOT / "Directory.Build.props").read_bytes())
            for name in ABIS:
                p = Path("src") / name / (name + ".csproj")
                (root / p).parent.mkdir(parents=True)
                (root / p).write_bytes((ROOT / p).read_bytes())
            self.assertEqual(version(root), version())
            p = root / "src/Opsis.UI.Wpf/Opsis.UI.Wpf.csproj"
            original = p.read_text()
            p.write_text(original.replace("<Version>$(OpsisUiVersion)</Version>", "<Version>0.6.1</Version>"))
            with self.assertRaises(ValueError):
                version(root)
            p.write_text(original.replace("<AssemblyVersion>0.6.1.0</AssemblyVersion>", "<AssemblyVersion>0.7.0.0</AssemblyVersion>"))
            with self.assertRaises(ValueError):
                version(root)

if __name__ == "__main__":
    unittest.main()
