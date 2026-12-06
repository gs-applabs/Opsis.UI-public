import json, tempfile, subprocess, sys, unittest
from pathlib import Path
from unittest.mock import patch
import safe_runner as s
import offline_ai as a
import encoder_probe as e

class SafeLocalTests(unittest.TestCase):
    def test_child_exit_and_log(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"log"
            r=s.bounded([sys.executable,"-c","print('fixture');raise SystemExit(7)"],t,p,30,True)
            self.assertEqual(r.returncode,7);self.assertIn("fixture",r.stdout)
    def test_no_log_overwrite(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"log";p.write_text("original")
            with self.assertRaises(FileExistsError):s.bounded([sys.executable,"-c","pass"],t,p,30)
            self.assertEqual(p.read_text(),"original")
    def test_timeout(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"log"
            with self.assertRaises(subprocess.TimeoutExpired):s.bounded([sys.executable,"-c","import time;time.sleep(30)"],t,p,1)
            self.assertTrue(p.exists())
    def test_cpu_environment(self):
        with tempfile.TemporaryDirectory() as t:
            r=s.bounded([sys.executable,"-c","import os;assert os.environ['HIP_VISIBLE_DEVICES']=='';assert os.environ['CUDA_VISIBLE_DEVICES']==''"],t,Path(t)/"log",30,True)
            self.assertEqual(r.returncode,0)
    def test_cpu_capabilities_no_import(self):
        with patch.object(a.importlib.util,"find_spec",return_value=True),patch.object(a.shutil,"which",return_value="fixture"):
            r=a.capabilities(True);self.assertTrue(r["cpuOnly"]);self.assertFalse(r["gpuAvailable"]);self.assertFalse(r["runtimeReady"])
    def test_cpu_encoder_excludes_amf(self):
        with patch.object(e.shutil,"which",return_value="fixture"),patch.object(e,"invoke",return_value=subprocess.CompletedProcess([],0," V..... libvpx-vp9\n V..... h264_amf","")),patch.object(e,"probe_one",return_value={"status":"PASS"}) as probe:
            e.run("cpu");self.assertEqual(probe.call_count,1);self.assertEqual(probe.call_args.args[0],"libvpx-vp9")
    def test_atomic_summary(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"summary.json";s.atomic_json(p,{"a":1});s.atomic_json(p,{"a":2})
            self.assertEqual(json.loads(p.read_text()),{"a":2});self.assertFalse(p.with_suffix(".tmp").exists())

    def test_publish_existing(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);src=p/"new";src.write_bytes(b"new");dst=p/"old";dst.write_bytes(b"old")
            with self.assertRaises(FileExistsError):s.publish_outputs(((src,dst),))
            self.assertEqual(dst.read_bytes(),b"old")
    def test_publish_rollback(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);src=p/"new";src.write_bytes(b"new");dst=p/"dest"
            with self.assertRaises(OSError):s.publish_outputs(((src,dst),(p/"missing",p/"other")))
            self.assertFalse(dst.exists());self.assertEqual(src.read_bytes(),b"new")
    def test_encode_refuses_existing(self):
        from engine import encode
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"video.webm";p.write_bytes(b"approved")
            with self.assertRaises(FileExistsError):encode(None,p,64,64,24,1)
            self.assertEqual(p.read_bytes(),b"approved")
    def test_invalid_frame_no_publish(self):
        import numpy as np
        from engine import encode
        class Bad:
            def frame(self,t):
                return np.zeros((32,32,3) if t==0 or t==1 else (16,16,3),np.uint8)
        import shutil
        if not shutil.which("ffmpeg"):self.skipTest("ffmpeg unavailable")
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"video.webm"
            with self.assertRaises(ValueError):encode(Bad(),p,32,32,24,1)
            self.assertFalse(p.exists());self.assertFalse(p.with_suffix(".webp").exists())
            self.assertEqual(list(Path(t).iterdir()),[])
