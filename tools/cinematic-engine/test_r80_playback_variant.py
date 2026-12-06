import copy
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from playback_variant import derive, validate, encode_command, digest


class VariantTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root/'master.webm'
        self.source.write_bytes(b'fixture')
        self.queue = self.root/'queue.json'
        self.output = self.root/'demo-PLAYBACK-CANDIDATE.webm'
        self.approval = {'sceneId':'fixture','approved':True,'mediaSHA256':digest(self.source)}
        self.scene = {'id':'fixture','finalApproved':True,'state':'approved-test','validation':{'sha256':digest(self.source)}}
        self.save()
        self.doc = {'streams':[dict(codec_type='video',codec_name='vp9',width=960,height=540,pix_fmt='yuv420p',r_frame_rate='24/1',avg_frame_rate='24/1')],
                    'format':{'format_name':'matroska,webm','duration':'2.000'},
                    'frames':[dict(width=960,height=540,best_effort_timestamp_time=str(round(i/24,3))) for i in range(48)]}
    def save(self):
        self.queue.write_text(json.dumps({'scenes':[self.scene]}))
    def run_derive(self, profile=(960,540,24), **kwargs):
        return derive(self.queue,'fixture',self.source,self.approval,self.output,profile,**kwargs)
    def test_profile(self):
        self.assertEqual(validate(self.doc,(960,540,24),2)['decodedFrames'],48)
    def test_invalid_profiles(self):
        for profile in [(640,360,24),(960,540,30),(1920,1080,True)]:
            with self.subTest(profile=profile), self.assertRaises(ValueError):self.run_derive(profile)
    def test_bad_duration(self):
        self.doc['format']['duration']='nan'
        with self.assertRaises(ValueError):validate(self.doc,(960,540,24),2)
    def test_extra_stream(self):
        self.doc['streams'].append({'codec_type':'audio'})
        with self.assertRaises(ValueError):validate(self.doc,(960,540,24),2)
    def test_wrong_codec(self):
        self.doc['streams'][0]['codec_name']='h264'
        with self.assertRaises(ValueError):validate(self.doc,(960,540,24),2)
    def test_missing_frame(self):
        self.doc['frames'].pop()
        with self.assertRaises(ValueError):validate(self.doc,(960,540,24),2)
    def test_duplicate_pts(self):
        self.doc['frames'][1]['best_effort_timestamp_time']='0'
        with self.assertRaises(ValueError):validate(self.doc,(960,540,24),2)
    def test_wrong_frame_size(self):
        self.doc['frames'][1]['width']=1280
        with self.assertRaises(ValueError):validate(self.doc,(960,540,24),2)
    def test_hold(self):
        self.scene['excludedFromInstaller']=True;self.save()
        with self.assertRaises(ValueError):self.run_derive()
        self.assertFalse(self.output.exists())
    def test_tamper(self):
        self.source.write_bytes(b'changed')
        with self.assertRaises(ValueError):self.run_derive()
    def test_existing(self):
        self.output.write_bytes(b'keep')
        with self.assertRaises(FileExistsError):self.run_derive()
        self.assertEqual(self.output.read_bytes(),b'keep')
    def test_existing_sidecar(self):
        self.output.with_suffix('.json').write_text('keep')
        with self.assertRaises(FileExistsError):self.run_derive()
        self.assertFalse(self.output.exists())
    def test_unknown_ram(self):
        with patch('playback_variant.available_ram',return_value=None),self.assertRaises(RuntimeError):self.run_derive()
    def test_unsafe_suffix(self):
        self.output=self.root/'production.webm'
        with self.assertRaises(ValueError):self.run_derive()
    def test_command_cpu_only(self):
        cmd=encode_command('ffmpeg',self.source,self.output,(960,540,24),30)
        self.assertEqual(cmd[cmd.index('-hwaccel')+1],'none')
        self.assertEqual(cmd[cmd.index('-c:v')+1],'libvpx-vp9')
        self.assertEqual(cmd[cmd.index('-frames:v')+1],'720')
        self.assertIn('-n',cmd)
    def test_snapshot_verified_before_probe(self):
        with patch('playback_variant.available_ram',return_value=4*1024**3),patch('playback_variant.digest',return_value='bad'),patch('playback_variant.probe') as probe:
            with self.assertRaisesRegex(ValueError,'snapshot'):self.run_derive()
            probe.assert_not_called()
            self.assertFalse(self.output.exists())


if __name__ == '__main__':unittest.main()
