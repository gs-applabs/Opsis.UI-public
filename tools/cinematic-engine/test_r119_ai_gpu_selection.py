import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from ai_gpu_selection import select_gpu, probe_torch_device


class GPUSelection(unittest.TestCase):
    names = ['AMD Radeon(TM) Graphics', 'AMD Radeon RX 7900 GRE']

    def test_single(self):
        self.assertEqual(select_gpu(self.names[:1]), 0)

    def test_ambiguous(self):
        for index in (None, 0, 1):
            with self.assertRaisesRegex(ValueError, 'multiple GPUs'): select_gpu(self.names, index)

    def test_exact_name(self):
        self.assertEqual(select_gpu(self.names, expected_name='amd radeon rx 7900 gre'), 1)
        with self.assertRaises(ValueError): select_gpu(self.names, expected_name='7900 GRE')

    def test_index_name_mismatch(self):
        with self.assertRaisesRegex(ValueError, 'mismatch'): select_gpu(self.names, 0, self.names[1])
        self.assertEqual(select_gpu(self.names, 1, self.names[1]), 1)

    def test_duplicate_names(self):
        with self.assertRaises(ValueError): select_gpu(['same', 'same'], expected_name='same')
        self.assertEqual(select_gpu(['same', 'same'], 1, 'same'), 1)

    def test_bad_inventory(self):
        for names in ([], [''], ['gpu', None], ['gpu'] * 65, 'gpu'):
            with self.assertRaises(ValueError): select_gpu(names)
        for index in (-1, 2, True, 0.0):
            with self.assertRaises(ValueError): select_gpu(self.names, index, self.names[1])

    def fixture(self):
        names = self.names
        state = {'device': 0, 'queried': []}
        @contextmanager
        def device(index):
            previous = state['device']; state['device'] = index
            try: yield
            finally: state['device'] = previous
        def prop(i):
            state['queried'].append(('property', i)); return SimpleNamespace(total_memory=(i+1)*8*1024**3)
        def mem(i):
            state['queried'].append(('memory', i)); return ((i+1)*4*1024**3,(i+1)*8*1024**3)
        gpu = SimpleNamespace(is_available=lambda: True, device_count=lambda: len(names), get_device_name=lambda i: names[i],
                              get_device_properties=prop, device=device, is_bf16_supported=lambda: state['device']==1, mem_get_info=mem)
        return SimpleNamespace(cuda=gpu, version=SimpleNamespace(hip='fixture',cuda=None)), state

    def test_probe_selected_device(self):
        torch, state = self.fixture()
        report = probe_torch_device(torch, expected_name=self.names[1])
        self.assertTrue(report['gpuAvailable']); self.assertEqual(report['gpuBackend'],'rocm'); self.assertEqual(report['gpuIndex'],1)
        self.assertTrue(report['bf16']); self.assertEqual(report['vramBytes'],16*1024**3); self.assertEqual(report['freeVRAMBytes'],8*1024**3)
        self.assertEqual(state['queried'],[('property',1),('memory',1)]); self.assertEqual(state['device'],0)

    def test_probe_ambiguous_no_access(self):
        torch, state = self.fixture(); report=probe_torch_device(torch)
        self.assertFalse(report['gpuAvailable']); self.assertIn('multiple GPUs',report['torchError']); self.assertEqual(state['queried'],[])
        self.assertEqual(len(report['gpuDevices']),2)

    def test_no_device(self):
        torch, state = self.fixture(); torch.cuda.is_available=lambda:False
        self.assertFalse(probe_torch_device(torch)['gpuAvailable']); self.assertEqual(state['queried'],[])

    def test_unknown_free_memory(self):
        torch, _ = self.fixture(); del torch.cuda.mem_get_info
        report=probe_torch_device(torch,expected_name=self.names[1]); self.assertTrue(report['gpuAvailable']); self.assertIsNone(report['freeVRAMBytes'])

if __name__ == '__main__': unittest.main()
