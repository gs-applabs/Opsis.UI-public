"""Bounded real-scene CPU benchmark; no production render or approval."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import time

SIZES = ((960,540),(1920,1080),(3840,2160))
BACKENDS = ('baseline','fast')
DURATION = 30
SAMPLES = 12


def schedule():
    return [i*DURATION/SAMPLES for i in range(SAMPLES+1)]


def peak_rss_bytes():
    if sys.platform.startswith('linux'):
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    return None


def worker(backend, width, height):
    if backend not in BACKENDS or (width,height) not in SIZES:
        raise ValueError('unsupported benchmark configuration')
    os.environ['OPSIS_CPU_ONLY'] = '1'
    import cv2
    import numpy as np
    from mechanical import MechanicalR2
    from mechanical_fast import MechanicalFast
    cv2.setNumThreads(1)
    start = time.perf_counter()
    scene = (MechanicalR2 if backend == 'baseline' else MechanicalFast)(width,height,DURATION)
    init = time.perf_counter()-start
    timings, hashes = [], []
    for t in schedule():
        start = time.perf_counter()
        frame = scene.frame(t)
        timings.append(time.perf_counter()-start)
        if frame.shape != (height,width,3) or frame.dtype != np.uint8:
            raise RuntimeError('invalid frame')
        hashes.append(hashlib.sha256(frame.tobytes()).hexdigest())
        del frame
    if hashes[0] != hashes[-1] or len(set(hashes)) < 2:
        raise RuntimeError('invalid loop or static output')
    return {'backend':backend,'width':width,'height':height,'samples':len(hashes),
            'sampleTimes':schedule(),'frameSHA256':hashes,'initSeconds':init,
            'medianFrameSeconds':statistics.median(timings[:-1]),'maxFrameSeconds':max(timings[:-1]),
            'peakProcessRSSBytes':peak_rss_bytes(),'opencvThreads':cv2.getNumThreads(),
            'numpy':np.__version__,'opencv':cv2.__version__,'python':platform.python_version(),
            'platform':platform.system(),'productionEligible':False}


def run():
    from resource_guard import available_ram
    ram = available_ram()
    if ram is None or ram < 2*1024**3:
        raise RuntimeError('benchmark requires 2 GiB available RAM')
    env = dict(os.environ,OPSIS_CPU_ONLY='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
    reports = []
    for w,h in SIZES:
        pair = []
        for backend in BACKENDS:
            print(f'Benchmark {w}x{h} {backend}', file=sys.stderr,flush=True)
            result = subprocess.run([sys.executable,str(Path(__file__).resolve()),'--worker',backend,str(w),str(h)],
                                    env=env,stdin=subprocess.DEVNULL,capture_output=True,check=True,timeout=120)
            pair.append(json.loads(result.stdout))
        if pair[0]['frameSHA256'] != pair[1]['frameSHA256']:
            raise RuntimeError('candidate sampled pixels differ')
        reports.extend(pair)
    return {'schema':1,'scene':'14-mechanical-time-r2','scope':'sampled actual CPU scene frames; no encoding or visual approval',
            'availableRAMBytesAtStart':ram,'matchingFramePairs':len(SIZES)*len(schedule()),'reports':reports,
            'nativePlaybackCertified':False,'productionEligible':False}


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--worker',nargs=3,metavar=('BACKEND','W','H'))
    a=p.parse_args()
    print(json.dumps(worker(a.worker[0],int(a.worker[1]),int(a.worker[2])) if a.worker else run(),indent=2))
