import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from render_av1_candidate import main

class EntryTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        f=self.root/'ffmpeg.exe';p=self.root/'ffprobe.exe';f.touch();p.touch()
        self.args=['--scene','demo','--output',str(self.root/'demo-AV1-CANDIDATE.webm'),
                   '--ffmpeg',str(f),'--ffprobe',str(p),'--gpu-consent']
    def rejected(self,args):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit): main(args)
    def test_explicit_consent(self): self.rejected(self.args[:-1])
    def test_candidate_name(self):
        a=self.args.copy();a[3]='production.webm';self.rejected(a)
    def test_missing_tool(self):
        a=self.args.copy();a[5]='missing.exe';self.rejected(a)
    def test_scene_bridge(self):
        registry=Mock();factory=Mock();registry.SCENES={'demo':factory}
        with patch.dict(sys.modules,{'scenes':registry}), patch('render_av1_candidate.encode_candidate') as encode:
            main(self.args);factory.assert_called_once_with(3840,2160,30)
            encode.assert_called_once();self.assertIs(encode.call_args.kwargs['consent'],True)
    def test_unknown_scene(self):
        registry=Mock();registry.SCENES={}
        with patch.dict(sys.modules,{'scenes':registry}): self.rejected(self.args)

if __name__=='__main__': unittest.main()
