import unittest
from vulkan_resource_safety import MIB, host_reserve, require_host_headroom, destroy_resources


class FakeResource:
    def __init__(self, label, calls, fail=False):
        self.label, self.calls, self.fail = label, calls, fail

    def destroy(self):
        self.calls.append(self.label)
        if self.fail:
            raise RuntimeError(self.label)


class HostSafetyTests(unittest.TestCase):
    def test_exact_budget(self):
        self.assertEqual(host_reserve(3840, 2160, 200*MIB), 656*MIB+3840*2160*64)

    def test_dimension_bound(self):
        for args in ((0,1080,0),(1920,2161,0),(True,1080,0),(32,32,513*MIB),(32,32,-1)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                host_reserve(*args)

    def test_unknown_ram(self):
        for value in (None, True, 0, '4096', float('inf')):
            with self.subTest(value=value), self.assertRaises(RuntimeError):
                require_host_headroom(32,32,reader=lambda:value)

    def test_insufficient_ram(self):
        with self.assertRaises(RuntimeError):
            require_host_headroom(3840,2160,reader=lambda:256*MIB)

    def test_exact_threshold(self):
        n=host_reserve(1920,1080,128*MIB)
        self.assertEqual(require_host_headroom(1920,1080,128*MIB,reader=lambda:n)['minimumHostRAMBytes'],n)
        with self.assertRaises(RuntimeError):
            require_host_headroom(1920,1080,128*MIB,reader=lambda:n-1)

    def test_no_measurement_claim(self):
        report=require_host_headroom(64,64,reader=lambda:1024*MIB)
        for k in ('peakHostRAMMeasured','physicalVRAMMeasured','includesDriverOverhead'):
            self.assertIs(report[k],False)

    def test_cleanup_order(self):
        calls=[]
        destroy_resources([FakeResource('a',calls),FakeResource('b',calls)],FakeResource('device',calls))
        self.assertEqual(calls,['b','a','device'])

    def test_cleanup_continues(self):
        calls=[]
        with self.assertRaises(ExceptionGroup) as ctx:
            destroy_resources([FakeResource('a',calls,True),FakeResource('b',calls,True)],FakeResource('device',calls))
        self.assertEqual(calls,['b','a','device']);self.assertEqual(len(ctx.exception.exceptions),2)

    def test_primary_exception_preserved(self):
        calls=[];primary=ValueError('render failure')
        with self.assertRaises(ValueError) as ctx:
            try:
                raise primary
            finally:
                destroy_resources([FakeResource('a',calls,True)],FakeResource('device',calls,True),primary=primary)
        self.assertIs(ctx.exception,primary);self.assertEqual(calls,['a','device']);self.assertEqual(len(primary.__notes__),2)

    def test_unrelated_outer_exception_does_not_hide_cleanup(self):
        calls=[]
        try:
            raise ValueError('unrelated caller exception')
        except ValueError:
            with self.assertRaises(ExceptionGroup):
                destroy_resources([],FakeResource('device',calls,True))
        self.assertEqual(calls,['device'])

    def test_device_failure_visible(self):
        calls=[]
        with self.assertRaises(ExceptionGroup):
            destroy_resources([],FakeResource('device',calls,True))
        self.assertEqual(calls,['device'])


if __name__=='__main__':unittest.main()
