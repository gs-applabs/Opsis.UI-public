"""Explicit real CPU FFmpeg raw pipe check; never selects AMF or GPU."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import numpy as np
from scene_stream import stream_frames


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg tools unavailable')
class RealPipe(unittest.TestCase):
    def test_lossless_4k_frames(self):
        w,h,n=3840,2160,12
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'check.mkv'
            def frame(i):
                a=np.zeros((h,w,3),np.uint8)
                a[:,:,1]=i*10
                a[300:500,100+i*5:300+i*5,2]=255
                return a.tobytes()
            cmd=['ffmpeg','-hide_banner','-v','error','-f','rawvideo','-pix_fmt','bgr24',
                 '-s',f'{w}x{h}','-r','60','-i','-','-frames:v',str(n),'-c:v','ffv1',
                 '-pix_fmt','bgr0','-threads','2',str(path)]
            proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,bufsize=0,stdout=subprocess.DEVNULL)
            result=stream_frames(proc,frame,n,total_seconds=60,idle_seconds=15,progress=lambda _:None)
            self.assertEqual(result['framesSent'],n)
            probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames','-show_entries',
                 'stream=width,height,nb_read_frames,r_frame_rate,codec_name','-of','json',str(path)],timeout=30))['streams'][0]
            self.assertEqual((probe['width'],probe['height'],int(probe['nb_read_frames']),probe['r_frame_rate']), (w,h,n,'60/1'))
            raw=subprocess.Popen(['ffmpeg','-v','error','-threads','2','-i',str(path),'-f','rawvideo',
                                  '-pix_fmt','bgr24','-'],stdout=subprocess.PIPE)
            try:
                for i in range(n):
                    data=raw.stdout.read(w*h*3)
                    self.assertEqual(hashlib.sha256(data).digest(),hashlib.sha256(frame(i)).digest())
                self.assertEqual(raw.wait(timeout=30),0)
            finally:
                if raw.poll() is None:raw.kill()
                raw.wait(timeout=10)
                raw.stdout.close()

if __name__=='__main__':unittest.main()
