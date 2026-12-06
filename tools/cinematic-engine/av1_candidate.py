"""Opt-in 4K60 AMF scene encoding; never grants release admission."""
import ctypes
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import sys
import subprocess
import tempfile
import time
from scene_stream import stream_frames

WIDTH, HEIGHT, FPS, DURATION = 3840, 2160, 60, 30
FRAMES = FPS * DURATION
MAX_BYTES = 512 * 1024**2
TARGET = ('1002', '744c')


def exact_target(log):
    ids = re.findall(r'Using device ([0-9a-f]{4}):([0-9a-f]{4})\s*\(', log, re.I)
    return bool(ids) and all((a.lower(), b.lower()) == TARGET for a, b in ids)


def command(ffmpeg, index, out):
    if type(index) is not int or not 0 <= index <= 31:
        raise ValueError('invalid adapter index')
    return [str(ffmpeg), '-hide_banner', '-nostdin', '-loglevel', 'info', '-nostats', '-n',
            '-init_hw_device', f'd3d11va=dx11:{index}', '-init_hw_device', 'amf=amf@dx11',
            '-filter_hw_device', 'amf', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s',
            f'{WIDTH}x{HEIGHT}', '-r', str(FPS), '-i', '-', '-vf', f'format=yuv420p,vpp_amf={WIDTH}:{HEIGHT}',
            '-frames:v', str(FRAMES), '-an', '-c:v', 'av1_amf', '-align', '64x16',
            '-fs', str(MAX_BYTES), '-f', 'webm', str(out)]


def validate_profile(meta, frames):
    streams = meta.get('streams', [])
    if len(streams) != 1:
        raise ValueError('expected one video stream')
    s = streams[0]
    expected = dict(codec_type='video', codec_name='av1', width=WIDTH, height=HEIGHT, pix_fmt='yuv420p')
    if any(s.get(k) != v for k, v in expected.items()) or int(s['nb_read_frames']) != FRAMES:
        raise ValueError('unexpected decoded stream profile')
    if any(Fraction(s[k]) != FPS for k in ('r_frame_rate', 'avg_frame_rate')):
        raise ValueError('unexpected frame rate')
    fmt = meta['format']
    if 'webm' not in fmt['format_name'].split(',') or not abs(float(fmt['duration'])-DURATION) <= .035:
        raise ValueError('unexpected format or duration')
    ts = [float(f['best_effort_timestamp_time']) for f in frames]
    if len(ts) != FRAMES or not all(math.isfinite(t) for t in ts) or any(b <= a for a,b in zip(ts, ts[1:])):
        raise ValueError('invalid frame timestamps')
    if any((f.get('width'), f.get('height')) != (WIDTH, HEIGHT) for f in frames):
        raise ValueError('unexpected frame dimensions')
    error = max(abs(t-i/FPS) for i,t in enumerate(ts))
    if error > .0015:
        raise ValueError('unexpected frame cadence')
    return {'width': WIDTH, 'height': HEIGHT, 'fps': FPS, 'decodedFrames': FRAMES,
            'durationSeconds': DURATION, 'maxCadenceDeviationSeconds': error}


def verify_media(path, ffmpeg='ffmpeg', ffprobe='ffprobe', timeout=120):
    path = Path(path)
    if not 0 < path.stat().st_size < MAX_BYTES:
        raise ValueError('output size limit reached')
    base = [str(ffprobe), '-v', 'error']
    def probe(args):
        p = subprocess.run(base + args + ['-of', 'json', str(path)], stdin=subprocess.DEVNULL,
                           capture_output=True, check=True, timeout=timeout)
        if p.stderr:
            raise ValueError('decode diagnostics present')
        return json.loads(p.stdout)
    meta = probe(['-count_frames', '-show_streams', '-show_format'])
    frames = probe(['-select_streams', 'v:0', '-show_frames', '-show_entries',
                    'frame=best_effort_timestamp_time,width,height'])['frames']
    report = validate_profile(meta, frames)
    subprocess.run([str(ffmpeg), '-v', 'error', '-xerror', '-nostdin', '-threads', '2',
                    '-i', str(path), '-f', 'null', '-'], stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, check=True, timeout=timeout)
    with path.open('rb') as f:
        report['sha256'] = hashlib.file_digest(f, 'sha256').hexdigest()
    return report


def encode_candidate(scene, path, *, ffmpeg, ffprobe, adapter_index=0, consent=False, timeout=3600):
    """Stream actual scene BGR frames. No fallback, install, or approval. Windows only."""
    if consent is not True or os.environ.get('OPSIS_CPU_ONLY') == '1':
        raise ValueError('explicit GPU consent required; CPU-only mode prohibited')
    if os.name != 'nt' or sys.version_info[:2] != (3, 15) or struct.calcsize('P') != 8 or ctypes.windll.shell32.IsUserAnAdmin():
        raise ValueError('non-admin Windows with Python 3.15 x64 required')
    if type(timeout) is not int or not 1 <= timeout <= 3600:
        raise ValueError('invalid encoder timeout')
    from safe_runner import require_new_paths, publish_outputs
    path = Path(path).absolute()
    report_path = path.with_suffix('.json')
    if path.suffix.lower() != '.webm':
        raise ValueError('expected WebM path')
    log = path.with_suffix('.encoder.log')
    require_new_paths((path, report_path, log))
    path.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(path.parent).free < 2 * 1024**3:
        raise ValueError('at least 2 GiB free disk space required')
    command(ffmpeg, adapter_index, path)  # Validate the index before initializing hardware.
    preflight = subprocess.run([str(ffmpeg), '-hide_banner', '-nostdin', '-loglevel', 'info',
                                '-init_hw_device', f'd3d11va=dx11:{adapter_index}', '-f', 'lavfi',
                                '-i', 'color=s=128x128:r=24', '-frames:v', '1', '-f', 'null', '-'],
                               stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=15)
    if not exact_target(preflight.stderr.decode('utf-8', errors='replace')):
        raise ValueError('adapter preflight PCI mismatch')
    def frame(t):
        f = scene.frame(t)
        if f.shape != (HEIGHT, WIDTH, 3) or str(f.dtype) != 'uint8':
            raise ValueError('invalid BGR frame')
        return f.tobytes()
    first = frame(0)
    if first != frame(DURATION):
        raise ValueError('nonperiodic scene endpoint')
    # Estimate CPU rendering time before starting the encoder. No change to frame count.
    samples = []
    for i in (1, FRAMES//3, 2*FRAMES//3):
        start = time.monotonic()
        frame(i/FPS)
        samples.append(time.monotonic()-start)
    estimate = round(sum(samples)/len(samples)*FRAMES, 3)
    print(f'CPU scene render estimate={estimate}s; hard stream budget={timeout}s', flush=True)
    if estimate > timeout:
        raise TimeoutError('estimated CPU rendering exceeds configured stream budget; encoder not started')
    with tempfile.TemporaryDirectory(prefix='.opsis-av1-', dir=path.parent) as tmp:
        stage = Path(tmp)/'video.webm'
        with log.open('xb') as stderr:
            proc = subprocess.Popen(command(ffmpeg, adapter_index, stage), stdin=subprocess.PIPE,
                                    stdout=subprocess.DEVNULL, stderr=stderr, bufsize=0)
            try:
                stream = stream_frames(proc, lambda i: first if i == 0 else frame(i/FPS), FRAMES,
                                       total_seconds=timeout, idle_seconds=min(60,timeout),
                                       progress=lambda msg: print(msg,flush=True))
            except BaseException:
                stderr.flush()
                with log.open('rb') as details:
                    details.seek(max(0,log.stat().st_size-8192))
                    print(details.read().decode('utf-8',errors='replace'),flush=True)
                raise
        with log.open('rb') as f:
            identity = f.read(1024*1024).decode('utf-8', errors='replace')
        if not exact_target(identity):
            raise ValueError('actual encode log lacks exact target PCI identity')
        report = verify_media(stage, ffmpeg, ffprobe)
        report.update(stream, estimatedCPURenderSeconds=estimate, encoderTimeoutSeconds=timeout,
                      schema=1, encoder='av1_amf', targetPci='1002:744C', verifiedPciLog=True,
                      productionEligible=False, nativePlaybackCertified=False, aiCertified=False)
        staged_report = Path(tmp)/'report.json'
        staged_report.write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
        publish_outputs(((stage, path), (staged_report, report_path)))
        return report
