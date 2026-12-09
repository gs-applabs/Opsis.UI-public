"""Offline synthetic API smoke; no downloads, GPU use or model inference."""
import importlib.metadata as md
import inspect
import json
import os
import tempfile
from pathlib import Path
import unittest

os.environ['HF_HUB_OFFLINE']='1'
os.environ['TRANSFORMERS_OFFLINE']='1'
os.environ['CUDA_VISIBLE_DEVICES']=''
os.environ['HIP_VISIBLE_DEVICES']=''
os.environ['OPSIS_CPU_ONLY']='1'

class OptionalAI(unittest.TestCase):
    def test_safetensors_roundtrip(self):
        import numpy as np
        from safetensors.numpy import save_file,load_file
        from tensor_structure import inspect_safetensors
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'fixture.safetensors'
            a=np.arange(8,dtype=np.float32)
            save_file({'fixture':a},str(p))
            self.assertEqual(inspect_safetensors(p)['tensorCount'],1)
            np.testing.assert_array_equal(load_file(str(p))['fixture'],a)
    def test_pipeline_api(self):
        from diffusers import LTXImageToVideoPipeline
        params=inspect.signature(LTXImageToVideoPipeline.__call__).parameters
        for key in ('image','prompt','width','height','num_frames','frame_rate','num_inference_steps','generator','output_type'):
            self.assertIn(key,params)
        self.assertTrue(callable(LTXImageToVideoPipeline.from_pretrained))
        self.assertTrue(callable(LTXImageToVideoPipeline.enable_model_cpu_offload))
    def test_cpu_torch(self):
        import torch
        a=torch.arange(16,dtype=torch.float32,device='cpu')
        self.assertEqual(float((a*a).sum().item()),1240.)
    def test_tokenizer_and_accelerate_import(self):
        import sentencepiece
        from accelerate import Accelerator
        from transformers import T5EncoderModel
        self.assertTrue(callable(sentencepiece.SentencePieceProcessor))
        self.assertTrue(callable(Accelerator))
        self.assertTrue(callable(T5EncoderModel))

if __name__=='__main__':
    print(json.dumps({'scope':'offline API and synthetic CPU checks, not inference','packages':{n:md.version(n) for n in ('torch','diffusers','transformers','accelerate','safetensors','sentencepiece')}},indent=2),flush=True)
    unittest.main(verbosity=2)
