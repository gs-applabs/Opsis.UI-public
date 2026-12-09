import os, sys, types, unittest
from contextlib import nullcontext
from unittest.mock import patch
import offline_ai as a

class GPUCapabilitiesTest(unittest.TestCase):
    def runtime(self,hip=None,cuda=None,available=True):
        gpu=types.SimpleNamespace(is_available=lambda:available,get_device_name=lambda n:"test device",
            get_device_properties=lambda n:types.SimpleNamespace(total_memory=16*1024**3),
            is_bf16_supported=lambda:True,device_count=lambda:1,device=lambda n:nullcontext(),
            mem_get_info=lambda n:(8*1024**3,16*1024**3))
        return types.SimpleNamespace(cuda=gpu,version=types.SimpleNamespace(hip=hip,cuda=cuda))
    def probe(self,torch):
        with patch.dict(os.environ,{"OPSIS_CPU_ONLY":"0"}),patch.dict(sys.modules,{"torch":torch}),patch.object(a.importlib.util,"find_spec",return_value=True),patch.object(a.shutil,"which",return_value="/fixture"):
            return a.capabilities()
    def test_rocm(self):
        r=self.probe(self.runtime(hip="fixture HIP"))
        self.assertEqual(r["gpuBackend"],"rocm")
        self.assertTrue(r["runtimeReady"])
        self.assertEqual(r["freeVRAMBytes"],8*1024**3)
        self.assertFalse(r["inferenceCertified"])
    def test_cuda(self):
        self.assertEqual(self.probe(self.runtime(cuda="fixture CUDA"))["gpuBackend"],"cuda")
    def test_unknown_backend(self):
        self.assertFalse(self.probe(self.runtime())["runtimeReady"])
    def test_cpu_only(self):
        r=self.probe(self.runtime(available=False))
        self.assertFalse(r["gpuAvailable"])
        self.assertFalse(r["runtimeReady"])
    def test_driver_error(self):
        t=self.runtime(hip="fixture HIP")
        t.cuda.get_device_name=lambda n:(_ for _ in ()).throw(RuntimeError("driver failure"))
        r=self.probe(t)
        self.assertFalse(r["runtimeReady"])
        self.assertEqual(r["torchError"],"driver failure")
    def test_missing_memory_api(self):
        t=self.runtime(hip="fixture HIP");del t.cuda.mem_get_info
        r=self.probe(t)
        self.assertIsNone(r["freeVRAMBytes"])
        self.assertTrue(r["runtimeReady"])
