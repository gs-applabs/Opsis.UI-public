import unittest
from unittest.mock import patch, Mock
import sys
from adaptive_playback import plan_monitors, approved_monitor_intent

class AdaptiveTests(unittest.TestCase):
    def setUp(self):
        self.intent = {'sceneId':'a','canonicalSHA256':'a'*64,'approvalVerified':True,'settingsWritten':False}
        self.monitors = [{'id':'A','pixels':(1920,1080)}, {'id':'B','pixels':(3440,1440)}]
    def test_multi(self):
        p = plan_monitors(self.intent,(3840,2160),self.monitors)
        self.assertEqual([x['viewportSize'] for x in p['monitors']],[(1920,1080),(2560,1440)])
        self.assertFalse(p['settingsWritten']); self.assertFalse(p['nativePlaybackCertified'])
    def test_upscale(self):
        p=plan_monitors(self.intent,(1920,1080),self.monitors)
        self.assertTrue(p['monitors'][1]['upscaleNeeded'])
    def test_bad_monitor(self):
        for m in ([], self.monitors*2, [{'id':'','pixels':(1920,1080)}], [{'id':'x','pixels':(0,1080)}]):
            with self.subTest(m=m), self.assertRaises(ValueError): plan_monitors(self.intent,(1920,1080),m)
    def test_unapproved(self):
        with self.assertRaises(ValueError): plan_monitors({**self.intent,'approvalVerified':False},(1920,1080),self.monitors)
    def test_low_resolution_master(self):
        with self.assertRaises(ValueError): plan_monitors(self.intent,(1280,720),self.monitors)
    def test_portrait(self):
        p=plan_monitors(self.intent,(1920,1080),[{'id':'P','pixels':(1080,1920)}])
        self.assertEqual(p['monitors'][0]['viewportSize'],(1080,607))
    def test_approval_bridge(self):
        gate=Mock(); host=Mock()
        gate.certify.return_value={'technicalPass':True,'approvalVerified':True,'canonicalSHA256':'a'*64,'width':1920,'height':1080}
        host.playback_intent.return_value=self.intent
        with patch.dict(sys.modules,{'release_gate':gate,'host_playback_contract':host}):
            p=approved_monitor_intent('q','a','m',{},self.monitors)
            self.assertEqual(p['canonicalSHA256'],'a'*64)
            gate.certify.assert_called_once_with('q','a','m',{})
            gate.certify.return_value['canonicalSHA256']='b'*64
            with self.assertRaises(ValueError): approved_monitor_intent('q','a','m',{},self.monitors)
    def test_gate_failure(self):
        gate=Mock(); host=Mock(); gate.certify.side_effect=ValueError('not approved')
        with patch.dict(sys.modules,{'release_gate':gate,'host_playback_contract':host}):
            with self.assertRaisesRegex(ValueError,'not approved'): approved_monitor_intent('q','a','m',{},self.monitors)
            host.playback_intent.assert_not_called()
if __name__=='__main__': unittest.main()
