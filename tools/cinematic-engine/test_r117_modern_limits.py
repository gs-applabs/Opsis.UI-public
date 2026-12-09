import unittest
from vulkan_resource_plan import plan, check_native_limits

COMBINED='max-bind-groups-plus-vertex-buffers'
COMPONENTS='max-inter-stage-shader-components'
VARIABLES='max-inter-stage-shader-variables'
IDENTITY=dict(backend='Vulkan',python_version='0.33.0',native_version=(29,0,1,1))

class ModernLimits(unittest.TestCase):
    def setUp(self):
        self.req=plan(64,64,64,1024,576,48,2,192)['requirements']
        self.limits={**self.req,COMBINED:0};del self.limits[COMPONENTS]
    def check(self,req=None,limits=None,**identity):
        return check_native_limits(self.req if req is None else req,self.limits if limits is None else limits,**{**IDENTITY,**identity})
    def test_exact_modern(self):
        r=self.check();self.assertEqual(r['unexposedLimits'],sorted([COMBINED,COMPONENTS]));self.assertEqual(r['strictLimitsChecked'],len(self.req)-2);self.assertTrue(r['requiresNativePipelineValidation']);self.assertFalse(r['unexposedLimitsCertified'])
    def test_other_runtimes_fail(self):
        for identity in ({'python_version':'0.33.1'},{'native_version':(29,0,1,2)},{'backend':'D3D12'}):
            with self.subTest(identity=identity),self.assertRaises(RuntimeError):self.check(**identity)
    def test_other_limits_strict(self):
        for key in self.req.keys()-{COMBINED,COMPONENTS}:
            with self.subTest(key=key),self.assertRaises(RuntimeError):self.check(limits={**self.limits,key:self.req[key]-1})
    def test_positive_limits_strict(self):
        for key in (COMBINED,COMPONENTS):
            with self.subTest(key=key),self.assertRaises(RuntimeError):self.check(limits={**self.limits,key:1})
    def test_combined_missing_rejected(self):
        with self.assertRaises(RuntimeError):self.check(limits={k:v for k,v in self.limits.items() if k!=COMBINED})
    def test_malformed_rejected(self):
        for key in (COMBINED,COMPONENTS):
            for bad in (False,None,-1,'0',0.0):
                with self.subTest(key=key,bad=bad),self.assertRaises(RuntimeError):self.check(limits={**self.limits,key:bad})
        with self.assertRaises(RuntimeError):self.check(limits={**self.limits,COMPONENTS:0})
    def test_conflict_rejected(self):
        with self.assertRaises(RuntimeError):self.check(limits={**self.limits,COMBINED.replace('-','_'):8})
    def test_bad_plan_rejected(self):
        for changes in ({COMBINED:5},{COMPONENTS:49},{VARIABLES:17},{'max-vertex-buffers':2}):
            with self.subTest(changes=changes),self.assertRaises(RuntimeError):self.check(req={**self.req,**changes})
    def test_transparent_plan(self):
        req=plan(3840,2160,64,1024,576,48,2,192,rows=16)['requirements'];limits={**req,COMBINED:0};del limits[COMPONENTS]
        self.assertEqual(self.check(req,limits)['unexposedLimits'],sorted([COMBINED,COMPONENTS]))
    def test_exposed_values_not_deferred(self):
        self.assertFalse(self.check(limits=self.req)['requiresNativePipelineValidation'])

if __name__=='__main__':unittest.main()
