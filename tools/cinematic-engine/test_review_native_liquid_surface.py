import json,tempfile,unittest,contextlib,io
from pathlib import Path
from unittest.mock import patch
import review_native_liquid_surface as review
from safe_runner import require_new_paths

class ReviewNativeLiquidSurface(unittest.TestCase):
    def test_recipe_and_render_sidecar_are_distinct(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"review"
            def render(spec,output,**kwargs):
                require_new_paths((output,output.with_suffix(".json")))
                self.assertEqual(spec.name,"liquid-impact-input.json")
                self.assertTrue(json.loads(spec.read_text())["surface_audit"])
                output.write_bytes(b"fixture")
                output.with_suffix(".json").write_text("{}")
                return {"sha256":"fixture","decodedFrames":24,"changedFrames":23,
                    "simulationEvidence":{"blenderVersion":"fixture","surfaceAudit":{"samples":[]}}}
            with patch.object(review,"render_fluid",side_effect=render), patch.object(review,"verify_surface_audit"), contextlib.redirect_stdout(io.StringIO()):
                review.run(out)
            self.assertTrue((out/"liquid-impact-input.json").exists())
            self.assertTrue((out/"liquid-impact.json").exists())
            self.assertFalse(json.loads((out/"native-audit.json").read_text())["approved"])
            with self.assertRaises(FileExistsError): review.run(out)
