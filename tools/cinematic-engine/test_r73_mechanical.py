import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
import numpy as np
from mechanical import MechanicalR2
from mechanical_fast import MechanicalFast
from render_av1_candidate import main


class MechanicalParity(unittest.TestCase):
    def test_exact_pixels_and_loop(self):
        for w,h in ((320,180),(321,181)):
            baseline=MechanicalR2(w,h,30)
            fast=MechanicalFast(w,h,30)
            for t in (0,1/60,7.25,15.123,29+59/60,30):
                with self.subTest(w=w,h=h,t=t):
                    np.testing.assert_array_equal(fast.frame(t),baseline.frame(t))
            np.testing.assert_array_equal(fast.frame(0),fast.frame(30))
            self.assertFalse(np.array_equal(fast.frame(0),fast.frame(1)))

    def test_no_aliasing_or_state_mutation(self):
        fast=MechanicalFast(320,180,30)
        first=fast.frame(0)
        saved=first.copy()
        first.fill(0)
        np.testing.assert_array_equal(fast.frame(0),saved)
        self.assertTrue(all(x.flags.c_contiguous for pair in fast._gear_inputs for x in pair))

    def test_bridge_band_covers_all_nonzero_alpha(self):
        fast=MechanicalFast(321,181,30)
        covered=np.zeros_like(fast.bridge,dtype=bool)
        for roi,_,_ in fast._bridge_regions:
            self.assertFalse(covered[roi].any())
            covered[roi]=True
        self.assertTrue(covered[fast.bridge!=0].all())


class CandidateEntry(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        root=Path(t.name)
        f=root/'ffmpeg.exe';p=root/'ffprobe.exe';f.touch();p.touch()
        self.args=['--scene','14-mechanical-time-r2','--output',str(root/'demo-AV1-CANDIDATE.webm'),
                   '--ffmpeg',str(f),'--ffprobe',str(p),'--gpu-consent','--fast-mechanical']

    def test_opt_in_only(self):
        with patch('mechanical_fast.MechanicalFast') as factory,patch('render_av1_candidate.encode_candidate') as encode:
            main(self.args)
            factory.assert_called_once_with(3840,2160,30)
            self.assertIs(encode.call_args.args[0],factory.return_value)

    def test_other_scene_rejected(self):
        self.args[1]='demo'
        with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):main(self.args)

    def test_default_registry_unchanged(self):
        registry=Mock();factory=Mock();registry.SCENES={'14-mechanical-time-r2':factory}
        with patch.dict(sys.modules,{'scenes':registry}),patch('render_av1_candidate.encode_candidate') as encode:
            main(self.args[:-1]);factory.assert_called_once_with(3840,2160,30)
            self.assertIs(encode.call_args.args[0],factory.return_value)

if __name__=='__main__':unittest.main()
