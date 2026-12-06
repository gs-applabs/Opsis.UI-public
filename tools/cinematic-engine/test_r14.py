import json, shutil, tempfile, unittest, subprocess
from unittest.mock import patch
from pathlib import Path
import encoder_probe as e

class EncoderProbeTests(unittest.TestCase):
    def test_advertised(self):
        self.assertEqual(e.advertised(" V..... h264_amf AMD\n V....D libvpx-vp9 VP9\n A..... aac AAC\n"),{"h264_amf","libvpx-vp9"})
    def test_unavailable_runtime(self):
        with patch.object(e.shutil,"which",return_value=None):
            self.assertEqual(e.run()["checks"][0]["status"],"BLOCKED")
    def test_driver_failure(self):
        with tempfile.TemporaryDirectory() as t,patch.object(e,"invoke",return_value=subprocess.CompletedProcess([],1,"","No device")):
            r=e.probe_one("h264_amf",t)
            self.assertEqual(r["status"],"FAIL")
            self.assertFalse(r["productionEligible"])
    def test_wrong_codec(self):
        data={"streams":[{"codec_name":"h264","width":128,"height":128,"nb_read_frames":"24"}]}
        with tempfile.TemporaryDirectory() as t,patch.object(e,"invoke",side_effect=[subprocess.CompletedProcess([],0,"",""),subprocess.CompletedProcess([],0,json.dumps(data),"")]):
            self.assertEqual(e.probe_one("libvpx-vp9",t)["status"],"FAIL")
    def test_timeout(self):
        with tempfile.TemporaryDirectory() as t,patch.object(e,"invoke",side_effect=subprocess.TimeoutExpired("ffmpeg",60)):
            self.assertEqual(e.probe_one("av1_amf",t)["status"],"FAIL")
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg unavailable")
    def test_real_vp9(self):
        with tempfile.TemporaryDirectory() as t:
            r=e.probe_one("libvpx-vp9",t)
            self.assertEqual(r["status"],"PASS",r)
            self.assertEqual(r["decodedFrames"],24)
            self.assertFalse(r["productionEligible"])
