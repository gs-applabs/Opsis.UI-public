"""Exact temporal diagnostics and real FFmpeg candidate gate checks."""
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import temporal_verify as tv
from production_temporal import require_recipe_period, screen_candidate


class TemporalClosureTests(unittest.TestCase):
    def test_mae_acceleration_matches_reference(self):
        for a,b in ((bytes(range(256)),bytes(reversed(range(256)))), (b'\x00\xff',b'\xff\x00'), (b'123',b'123')):
            fast=tv.mae(a,b)
            with patch.object(tv,'_np',None):
                self.assertEqual(fast,tv.mae(a,b))
        with self.assertRaises(tv.VerificationError):
            tv.mae(b'1',b'12')

    def test_short_exact_cycle(self):
        hashes=list('abcd')*20
        frames=[bytes([ord(x)]) for x in hashes]
        self.assertEqual(tv.repeated_period(frames,hashes,20)['frames'],4)

    def test_reflection_detected_across_rotated_seam(self):
        # Whole loop, including endpoint symmetry; detect regardless of where it is cut.
        values=list('abcdedcb')
        for shift in range(len(values)):
            rotated=values[shift:]+values[:shift]
            self.assertEqual(tv.mirrored_period(rotated,4)['uniqueFrameUpperBound'],5)
        self.assertIsNone(tv.mirrored_period(list('abcdefgh'),4))
        self.assertIsNone(tv.mirrored_period(list('aaaaaaaa'),4))

    def test_invalid_profiles_rejected_without_decoder(self):
        for profile in ((160,90,60,61),(160,90,0,8),(True,90,20,8)):
            with self.assertRaises(tv.VerificationError):
                tv.analyze('not-a-file.webm',*profile)

    def test_real_recipe_preflight(self):
        spec={'layers':[{'mode':'motion_fields','cycles':1}]}
        with self.assertRaisesRegex(ValueError,'15s'):
            require_recipe_period(spec,30)
        spec['layers'][0]['second_half_scale']=.6
        self.assertEqual(require_recipe_period(spec,30)['wholeRecipeUniqueSeconds'],30)


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg unavailable')
class RealTemporalGateTests(unittest.TestCase):
    W,H,FPS,SECONDS=160,90,20,8

    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.root=Path(cls.tmp.name)
        cls.n=cls.FPS*cls.SECONDS
        cls.frames=[cls.frame(i/cls.n) for i in range(cls.n)]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def frame(cls,p):
        cx,cy=80+35*math.cos(2*math.pi*p),45+22*math.sin(2*math.pi*p)
        data=bytearray(45+(x*7+y*13)%70 for y in range(cls.H) for x in range(cls.W))
        for y in range(max(0,int(cy)-12),min(cls.H,int(cy)+13)):
            for x in range(max(0,int(cx)-12),min(cls.W,int(cx)+13)):
                d=math.hypot(x-cx,y-cy)
                if d<12:data[y*cls.W+x]+=int(100*(1-d/12))
        return bytes(data)

    def encode(self,name,frames):
        path=self.root/name
        subprocess.run(['ffmpeg','-v','error','-n','-f','rawvideo','-pix_fmt','gray','-s',f'{self.W}x{self.H}',
            '-r',str(self.FPS),'-i','-','-an','-c:v','libvpx-vp9','-pix_fmt','yuv420p','-deadline','realtime',
            '-cpu-used','8','-threads','2','-lossless','1',str(path)],input=b''.join(frames),check=True,timeout=120)
        return path

    def test_real_unique_loop_admitted_only_as_candidate(self):
        path=self.encode('unique.webm',self.frames)
        result=screen_candidate(path,self.W,self.H,self.FPS,self.SECONDS,None)
        self.assertEqual(result['temporalScreening']['metrics']['decodedFrames'],self.n)
        self.assertFalse(result['approved']);self.assertFalse(result['productionEligible'])

    def test_real_repeated_loop_rejected(self):
        path=self.encode('repeat.webm',self.frames[::2]*2)
        with self.assertRaisesRegex(ValueError,'REPEATED_SEGMENT'):
            screen_candidate(path,self.W,self.H,self.FPS,self.SECONDS,None)

    def test_real_mirrored_loop_rejected(self):
        half=self.frames[:self.n//2]
        path=self.encode('mirror.webm',half+half[::-1])
        with self.assertRaisesRegex(ValueError,'MIRRORED_LOOP'):
            screen_candidate(path,self.W,self.H,self.FPS,self.SECONDS,None)


if __name__=='__main__':
    unittest.main()
