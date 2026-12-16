"""Per-run evidence for the existing offline GPU authoring pipeline."""
import hashlib


class DenoisingEvidence:
    def __init__(self, gpu_index, steps):
        if type(gpu_index) is not int or gpu_index < 0 or type(steps) is not int or steps < 1:
            raise ValueError('invalid inference evidence specification')
        self.gpu_index = gpu_index
        self.steps = steps
        self.seen = 0

    def callback(self, pipe, step, timestep, kwargs):
        if type(step) is not int or step != self.seen or step >= self.steps:
            raise RuntimeError('missing, duplicate or out-of-order denoising step')
        latent = kwargs.get('latents')
        device = getattr(latent, 'device', None)
        if getattr(device, 'type', None) != 'cuda' or getattr(device, 'index', None) != self.gpu_index:
            raise RuntimeError('denoising latents not on the selected GPU')
        self.seen += 1
        return kwargs

    def finish(self, allocated, reserved):
        if self.seen != self.steps:
            raise RuntimeError('incomplete denoising evidence')
        if type(allocated) is not int or type(reserved) is not int or not 0 < allocated <= reserved:
            raise RuntimeError('invalid GPU allocator evidence')
        return {'denoisingGPUCallbacks': self.seen, 'allocatorPeakBytes': allocated,
                'allocatorReservedPeakBytes': reserved, 'actualGPUInferenceObserved': True,
                'gpuMemoryScope': 'PyTorch allocator only; not total adapter VRAM'}


def frame_evidence(frames, width, height, count):
    from PIL import Image
    if len(frames) != count or count < 2:
        raise ValueError('unexpected native frame count')
    hashes = []
    visible = False
    for frame in frames:
        if not isinstance(frame, Image.Image) or frame.size != (width, height):
            raise ValueError('invalid native frame')
        rgb = frame.convert('RGB')
        visible |= rgb.getbbox() is not None
        hashes.append(hashlib.sha256(rgb.tobytes()).hexdigest())
    unique = len(set(hashes))
    if not visible or unique < 2:
        raise ValueError('no observable generated motion')
    return {'nativeRawFrameSHA256': hashes, 'nativeDistinctFrames': unique,
            'nativeAdjacentDuplicates': sum(a == b for a, b in zip(hashes, hashes[1:])),
            'nativeEndpointsEqual': hashes[0] == hashes[-1],
            'nativeMotionObserved': True, 'manualVisualReviewRequired': True}
