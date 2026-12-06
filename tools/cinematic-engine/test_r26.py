import unittest,subprocess
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import test_r25
from ncnn_sequence import process_sequence,sequence_paths

class R26Sequence(unittest.TestCase):
    def setUp(self):
        self.fixture=test_r25.R25Tests();self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.p=self.fixture.p;self.folder=self.p/"frames";self.folder.mkdir()
        for i,c in enumerate([(100,40,20),(20,40,100),(30,120,40)]):Image.new("RGB",(32,24),c).save(self.folder/f"{i:08d}.png")
        self.output=self.p/"video.webm"
    def run_sequence(self,kind,end="hold"):
        f=self.fixture;f.bundle(kind)
        with patch.dict("os.environ",{"OPSIS_CPU_ONLY":"0"}),patch("ncnn_backend.bounded",side_effect=f.fake):
            return process_sequence(kind,f.root,f.manifest,self.folder,self.output,3,0 if kind=="realesrgan" else -1,end=end)
    def test_upscale_real_webm(self):
        r=self.run_sequence("realesrgan")
        self.assertEqual((r["outputFrames"],r["outputFps"],r["width"],r["height"]),(3,3,64,48))
        self.assertEqual(r["cadence"]["timestampCount"],3)
        self.assertTrue(all(x["provenance"]=="AI-upscaled" for x in r["frameProvenance"]))
        self.assertFalse(r["approved"])
    def test_rife_hold_real_webm(self):
        r=self.run_sequence("rife")
        self.assertEqual((r["outputFrames"],r["outputFps"],r["durationSeconds"]),(6,6,1))
        self.assertEqual([x["provenance"] for x in r["frameProvenance"]],["source-frame","AI-interpolated-midpoint","source-frame","AI-interpolated-midpoint","source-frame","endpoint-hold"])
    def test_rife_loop_real_webm(self):
        r=self.run_sequence("rife","loop")
        self.assertEqual(r["frameProvenance"][-1]["sourceIndices"],[2,0]);self.assertFalse(r["seamlessLoopCertified"])
    def test_gap(self):
        (self.folder/"00000001.png").unlink()
        with self.assertRaisesRegex(ValueError,"contiguous"):sequence_paths(self.folder)
    def test_bad_fps(self):
        with self.assertRaises(ValueError):process_sequence("rife",self.fixture.root,"none",self.folder,self.output,60,-1)
    def test_existing_output(self):
        self.output.write_bytes(b"old")
        with self.assertRaises(FileExistsError):process_sequence("rife",self.fixture.root,"none",self.folder,self.output,3,-1)
        self.assertEqual(self.output.read_bytes(),b"old")
    def test_failed_frame_does_not_publish(self):
        f=self.fixture;f.bundle("rife")
        with patch("ncnn_backend.bounded",return_value=subprocess.CompletedProcess([],1,"fail","")):
            with self.assertRaises(RuntimeError):process_sequence("rife",f.root,f.manifest,self.folder,self.output,3,-1)
        self.assertFalse(self.output.exists());self.assertFalse(self.output.with_suffix(".json").exists())
