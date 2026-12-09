import io
import subprocess
import sys
import time
import unittest
from scene_stream import stream_frames, write_all

class ShortPipe:
    def __init__(self): self.data=bytearray()
    def write(self, data):
        n=min(len(data),3); self.data.extend(data[:n]); return n

class StreamTests(unittest.TestCase):
    def launch(self, source):
        p=subprocess.Popen([sys.executable,'-c',source],stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,bufsize=0)
        self.addCleanup(lambda: p.kill() if p.poll() is None else None)
        return p
    def run_stream(self,p,frame,count=3,total=5,idle=1):
        return stream_frames(p,frame,count,total_seconds=total,idle_seconds=idle,progress=lambda _:None)
    def test_short_writes(self):
        p=ShortPipe();write_all(p,b'abcdefgh');self.assertEqual(p.data,b'abcdefgh')
    def test_no_progress(self):
        class P:
            def write(self,data):return 0
        with self.assertRaises(OSError):write_all(P(),b'a')
    def test_real_child(self):
        p=self.launch('import sys; assert len(sys.stdin.buffer.read())==3*1048577')
        self.assertEqual(self.run_stream(p,lambda _:b'x'*1048577)['framesSent'],3)
    def test_progress_extends_idle_not_total(self):
        p=self.launch('import sys; sys.stdin.buffer.read()')
        def frame(i):time.sleep(.12);return b'x'
        self.assertEqual(self.run_stream(p,frame,count=4,total=3,idle=.3)['framesSent'],4)
    def test_stalled_child_is_killed(self):
        p=self.launch('import time; time.sleep(20)')
        with self.assertRaisesRegex(TimeoutError,'no complete frame progress'):
            self.run_stream(p,lambda _:b'x'*4194304,total=3,idle=.25)
        self.assertIsNotNone(p.poll())
    def test_absolute_deadline(self):
        p=self.launch('import sys; sys.stdin.buffer.read()')
        def frame(i):time.sleep(.12);return b'x'
        with self.assertRaisesRegex(TimeoutError,'total deadline'):
            self.run_stream(p,frame,count=20,total=.5,idle=.4)
    def test_early_exit(self):
        p=self.launch('raise SystemExit(7)')
        with self.assertRaisesRegex(RuntimeError,'encoder (pipe error|exited)'):
            self.run_stream(p,lambda _:b'x'*4194304)
    def test_producer_error_preserved(self):
        p=self.launch('import sys;sys.stdin.buffer.read()')
        def frame(i):raise ValueError('bad frame')
        with self.assertRaisesRegex(ValueError,'bad frame'):self.run_stream(p,frame)
        self.assertIsNotNone(p.poll())
    def test_finalization(self):
        p=self.launch('import sys,time;sys.stdin.buffer.read();time.sleep(20)')
        with self.assertRaises(TimeoutError):self.run_stream(p,lambda _:b'x',total=.5,idle=.3)
    def test_invalid_budget(self):
        with self.assertRaises(ValueError):stream_frames(None,None,0,total_seconds=1,idle_seconds=1)

if __name__=='__main__':unittest.main()
