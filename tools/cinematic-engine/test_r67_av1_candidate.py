import unittest
from unittest.mock import patch
from av1_candidate import command, exact_target, validate_profile, encode_candidate, WIDTH, HEIGHT, FPS, FRAMES

class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.meta = {'streams':[dict(codec_type='video', codec_name='av1', width=WIDTH, height=HEIGHT,
                    pix_fmt='yuv420p', nb_read_frames=str(FRAMES), r_frame_rate='60/1', avg_frame_rate='60/1')],
                    'format':{'format_name':'matroska,webm','duration':'30.000'}}
        self.frames = [dict(best_effort_timestamp_time=str(round(i/FPS,3)), width=WIDTH, height=HEIGHT) for i in range(FRAMES)]
    def test_profile(self):
        self.assertEqual(validate_profile(self.meta,self.frames)['decodedFrames'],1800)
    def test_wrong_height(self):
        self.meta['streams'][0]['height']=1082
        with self.assertRaises(ValueError): validate_profile(self.meta,self.frames)
    def test_frame_dimensions(self):
        self.frames[9]['width']=1920
        with self.assertRaises(ValueError): validate_profile(self.meta,self.frames)
    def test_missing_frame(self):
        with self.assertRaises(ValueError): validate_profile(self.meta,self.frames[:-1])
    def test_duplicate_pts(self):
        self.frames[3]['best_effort_timestamp_time']=self.frames[2]['best_effort_timestamp_time']
        with self.assertRaises(ValueError): validate_profile(self.meta,self.frames)
    def test_extra_stream(self):
        self.meta['streams'].append({'codec_type':'audio'})
        with self.assertRaises(ValueError): validate_profile(self.meta,self.frames)
    def test_command(self):
        c=command('ffmpeg',0,'out.webm')
        self.assertIn('rawvideo',c);self.assertIn('av1_amf',c);self.assertIn('64x16',c)
        self.assertNotIn('hevc_amf',c);self.assertIn('-n',c)
        self.assertEqual(c[c.index('-vf')+1], 'format=yuv420p,vpp_amf=3840:2160')
    def test_wrong_adapter(self):
        with self.assertRaises(ValueError): command('ffmpeg',-1,'out.webm')
        self.assertFalse(exact_target('Using device 1002:164e (iGPU)'))
    def test_pci(self):
        self.assertTrue(exact_target('Using device 1002:744C (AMD)'))
        self.assertFalse(exact_target('Using device 1002:744C (AMD)\nUsing device 1002:164e (iGPU)'))
        self.assertFalse(exact_target('AMD GPU'))
    def test_consent(self):
        with self.assertRaises(ValueError): encode_candidate(None,'out.webm',ffmpeg='f',ffprobe='p')
    def test_cpu_only(self):
        with patch.dict('os.environ',{'OPSIS_CPU_ONLY':'1'}):
            with self.assertRaises(ValueError): encode_candidate(None,'out.webm',ffmpeg='f',ffprobe='p',consent=True)
    def test_duration(self):
        self.meta['format']['duration']='1.0'
        with self.assertRaises(ValueError): validate_profile(self.meta,self.frames)

if __name__=='__main__': unittest.main()
