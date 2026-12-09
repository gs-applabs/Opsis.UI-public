import unittest
from vulkan_resource_plan import plan, check_native_limits, LEGACY_UNEXPOSED

class PinnedNativeLimits(unittest.TestCase):
    def setUp(self):
        self.req=plan(64,64,64,1024,576,48,2,192)['requirements']
        self.limits={**self.req,**dict.fromkeys(LEGACY_UNEXPOSED,0)}
        self.identity=dict(backend='Vulkan',python_version='0.19.3',native_version=(22,1,0,5))

    def test_exact_pinned_zero_fields(self):
        e=check_native_limits(self.req,self.limits,**self.identity)
        self.assertEqual(e['unexposedLimits'],sorted(LEGACY_UNEXPOSED))
        self.assertEqual(e['strictLimitsChecked'],len(self.req)-4)
        self.assertTrue(e['requiresNativePipelineValidation'])
        self.assertFalse(e['unexposedLimitsCertified'])

    def test_new_runtime_remains_strict(self):
        for changed in ({'python_version':'0.20.0'},{'native_version':(22,1,0,6)},{'backend':'D3D12'}):
            with self.subTest(changed=changed), self.assertRaises(RuntimeError):
                check_native_limits(self.req,self.limits,**{**self.identity,**changed})

    def test_nonzero_insufficient(self):
        for key in LEGACY_UNEXPOSED:
            with self.subTest(key=key),self.assertRaises(RuntimeError):
                check_native_limits(self.req,{**self.limits,key:1},**self.identity)

    def test_missing_and_malformed_rejected(self):
        for key in LEGACY_UNEXPOSED:
            for bad in (None,False,-1,0.0,'0'):
                with self.subTest(key=key,bad=bad), self.assertRaises(RuntimeError):
                    check_native_limits(self.req,{**self.limits,key:bad},**self.identity)
            with self.assertRaises(RuntimeError):
                check_native_limits(self.req,{k:v for k,v in self.limits.items() if k!=key},**self.identity)

    def test_strict_fields_still_rejected(self):
        for key in self.req.keys()-LEGACY_UNEXPOSED.keys():
            with self.subTest(key=key),self.assertRaises(RuntimeError):
                check_native_limits(self.req,{**self.limits,key:self.req[key]-1},**self.identity)

    def test_conflicting_aliases(self):
        key='max-bind-groups-plus-vertex-buffers'
        with self.assertRaises(RuntimeError):
            check_native_limits(self.req,{**self.limits,key.replace('-','_'):8},**self.identity)

    def test_bad_combined_plan(self):
        with self.assertRaises(RuntimeError):
            check_native_limits({**self.req,'max-bind-groups-plus-vertex-buffers':5},self.limits,**self.identity)

    def test_transparent_plan(self):
        req=plan(3840,2160,64,1024,576,48,2,192,rows=16)['requirements']
        e=check_native_limits(req,{**req,**dict.fromkeys(LEGACY_UNEXPOSED,0)},**self.identity)
        self.assertEqual(len(e['unexposedLimits']),4)

    def test_real_positive_capabilities_not_deferred(self):
        e=check_native_limits(self.req,self.req,**self.identity)
        self.assertFalse(e['requiresNativePipelineValidation'])
        self.assertEqual(e['strictLimitsChecked'],len(self.req))

if __name__=='__main__': unittest.main()
