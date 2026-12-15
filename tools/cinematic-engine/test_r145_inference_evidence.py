from types import SimpleNamespace
import unittest
from PIL import Image
from ai_inference_evidence import DenoisingEvidence, frame_evidence


def latent(kind='cuda', index=1):
    return {'latents': SimpleNamespace(device=SimpleNamespace(type=kind, index=index))}


class InferenceEvidenceTests(unittest.TestCase):
    def test_selected_gpu_all_steps(self):
        e = DenoisingEvidence(1, 3)
        for i in range(3):
            kwargs = latent()
            self.assertIs(e.callback(None, i, None, kwargs), kwargs)
        self.assertEqual(e.finish(100, 120)['denoisingGPUCallbacks'], 3)

    def test_reject_cpu_or_wrong_gpu(self):
        for kwargs in (latent('cpu', None), latent(index=0), {}):
            with self.subTest(kwargs=kwargs), self.assertRaises(RuntimeError):
                DenoisingEvidence(1, 2).callback(None, 0, None, kwargs)

    def test_step_order_and_count(self):
        e = DenoisingEvidence(1, 2)
        with self.assertRaises(RuntimeError):
            e.callback(None, 1, None, latent())
        e.callback(None, 0, None, latent())
        with self.assertRaises(RuntimeError):
            e.callback(None, 0, None, latent())
        with self.assertRaises(RuntimeError):
            e.finish(100, 120)

    def test_memory_evidence(self):
        e = DenoisingEvidence(1, 1)
        e.callback(None, 0, None, latent())
        for a, r in ((0, 0), (10, 9), (True, 20)):
            with self.assertRaises(RuntimeError):
                e.finish(a, r)

    def test_native_frames_and_duplicates(self):
        a, b = Image.new('RGB', (4, 4), 'red'), Image.new('RGB', (4, 4), 'blue')
        q = frame_evidence([a, a, b], 4, 4, 3)
        self.assertEqual(q['nativeDistinctFrames'], 2)
        self.assertEqual(q['nativeAdjacentDuplicates'], 1)
        self.assertFalse(q['nativeEndpointsEqual'])
        self.assertTrue(q['manualVisualReviewRequired'])

    def test_reject_static_wrong_size_or_count(self):
        a = Image.new('RGB', (4, 4), 'red')
        b = Image.new('RGB', (2, 2), 'blue')
        for frames, count in (([a, a], 2), ([a, b], 2), ([a], 2)):
            with self.assertRaises(ValueError):
                frame_evidence(frames, 4, 4, count)


if __name__ == '__main__':
    unittest.main()
