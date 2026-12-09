import unittest
from low_end_policy import choose_probe_profile, PROFILES, MIB

class LowEndTests(unittest.TestCase):
    def test_fastest_eligible(self):
        m = {p: p[2]*2 for p in PROFILES}
        self.assertEqual(choose_probe_profile(4096*MIB, 4, m)['candidateProfile'], [1920,1080,60])
    def test_decode_headroom(self):
        self.assertEqual(choose_probe_profile(4096*MIB, 4, {PROFILES[0]:74.9, PROFILES[1]:40})['candidateProfile'], [1920,1080,30])
    def test_low_memory(self):
        self.assertEqual(choose_probe_profile(800*MIB, 4, {p:200 for p in PROFILES})['candidateProfile'], [960,540,24])
    def test_single_core(self):
        self.assertEqual(choose_probe_profile(4096*MIB, 1, {p:200 for p in PROFILES})['candidateProfile'], [960,540,24])
    def test_battery(self):
        self.assertEqual(choose_probe_profile(4096*MIB, 4, {p:200 for p in PROFILES}, battery_saver=True)['candidateProfile'], [1280,720,30])
    def test_unknown(self):
        for ram,cpu in ((None,4),(4096*MIB,None),(True,4),(0,4)):
            self.assertEqual(choose_probe_profile(ram,cpu,{PROFILES[0]:200})['mode'],'static')
    def test_missing_evidence(self):
        self.assertEqual(choose_probe_profile(4096*MIB,4,{})['mode'],'static')
    def test_no_claims(self):
        r=choose_probe_profile(4096*MIB,4,{PROFILES[0]:200})
        for k in ('nativePlaybackCertified','productionEligible','settingsWritten','gpuRequired'):
            self.assertIs(r[k],False)
    def test_invalid_measurement(self):
        for value in (True,float('nan'),float('inf'),-1,'60'):
            with self.assertRaises(ValueError):choose_probe_profile(4096*MIB,4,{PROFILES[0]:value})
    def test_invalid_profile(self):
        with self.assertRaises(ValueError):choose_probe_profile(4096*MIB,4,{(3840,2160,60):100})
    def test_invalid_power_flag(self):
        with self.assertRaises(ValueError):choose_probe_profile(4096*MIB,4,{},battery_saver=1)

if __name__=='__main__':unittest.main()
