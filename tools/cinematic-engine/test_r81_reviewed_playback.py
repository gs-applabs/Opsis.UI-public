import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from reviewed_playback import plan
from playback_variant import digest
from low_end_policy import MIB


class ReviewedPlaybackTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        root=Path(t.name);self.master=root/'master.webm';self.master.write_bytes(b'master')
        self.derivative=root/'derived.webm';self.derivative.write_bytes(b'derivative')
        self.sha=digest(self.master);self.queue=root/'queue.json'
        self.queue.write_text(json.dumps({'scenes':[{'id':'test','state':'approved-test','finalApproved':True,'validation':{'sha256':self.sha}}]}))
        self.approval={'sceneId':'test','approved':True,'mediaSHA256':self.sha}
        self.review={'scope':'playback-trial-only','approvedForPlaybackTrial':True,'sceneId':'test','sourceSHA256':self.sha,'mediaSHA256':digest(self.derivative),'profile':[1280,720,30]}
        self.measurements={(1920,1080,60):120,(1280,720,30):90}
        def make_doc(path,ffprobe):
            w,h,fps=(1920,1080,60) if path==self.master else (1280,720,30)
            return {'streams':[dict(codec_type='video',codec_name='vp9',width=w,height=h,pix_fmt='yuv420p',r_frame_rate=f'{fps}/1',avg_frame_rate=f'{fps}/1')],
                    'format':{'format_name':'matroska,webm','duration':'30.000'},
                    'frames':[dict(width=w,height=h,best_effort_timestamp_time=str(round(i/fps,3))) for i in range(fps*30)]}
        self.probe=patch('reviewed_playback.probe',side_effect=make_doc);self.probe.start();self.addCleanup(self.probe.stop)
    def select(self, variants=None, **kw):
        if variants is None:variants=[{'path':self.derivative,'review':self.review}]
        args=dict(measurements=self.measurements,ram=4096*MIB,cpus=6);args.update(kw)
        return plan(self.queue,'test',self.master,self.approval,variants,**args)
    def test_select_master(self):
        result=self.select();self.assertEqual(result['selectedMedia']['kind'],'canonical-master');self.assertEqual(result['candidateProfile'],[1920,1080,60]);self.assertFalse(result['settingsWritten'])
    def test_battery(self):
        result=self.select(battery_saver=True);self.assertEqual(result['selectedMedia']['kind'],'reviewed-playback-derivative');self.assertEqual(result['candidateProfile'],[1280,720,30]);self.assertFalse(result['productionEligible']);self.assertTrue(result['reverifyBeforeOpen'])
    def test_memory(self):
        self.assertEqual(self.select(ram=1100*MIB)['candidateProfile'],[1280,720,30])
    def test_unavailable_not_selected(self):
        result=self.select([],battery_saver=True);self.assertEqual(result['mode'],'static');self.assertIsNone(result['selectedMedia'])
    def test_unknown_evidence(self):
        self.assertEqual(self.select(measurements={})['mode'],'static')
    def test_r80_sidecar_is_not_review(self):
        self.review.pop('approvedForPlaybackTrial');self.review['approved']=False
        with self.assertRaisesRegex(ValueError,'separate playback review'):self.select()
    def test_wrong_parent_digest(self):
        self.review['sourceSHA256']='a'*64
        with self.assertRaises(ValueError):self.select()
    def test_tampered_derivative(self):
        self.derivative.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'digest mismatch'):self.select()
    def test_revoked_master(self):
        self.approval['approved']=False
        with self.assertRaises(ValueError):self.select()
    def test_duplicate_profile(self):
        item={'path':self.derivative,'review':self.review}
        with self.assertRaisesRegex(ValueError,'duplicate'):self.select([item,item])
    def test_invalid_measurement_even_if_unavailable(self):
        with self.assertRaises(ValueError):self.select(measurements={(960,540,24):float('nan')})
    def test_mismatch_profile(self):
        self.review['profile']=[960,540,24]
        with self.assertRaisesRegex(ValueError,'media profile'):self.select()

if __name__=='__main__':unittest.main()
