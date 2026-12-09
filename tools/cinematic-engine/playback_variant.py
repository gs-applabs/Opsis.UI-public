"""CPU-only playback candidate derivation; never modifies release approval."""
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
from fractions import Fraction

from asset_registry import admit_approved_media
from low_end_policy import PROFILES, MIN_RAM
from resource_guard import available_ram
from safe_runner import require_new_paths, publish_outputs

MAX_BYTES = 512 * 1024**2


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def probe(path, ffprobe, timeout=120):
    args = [str(ffprobe), '-v', 'error', '-threads', '2', '-protocol_whitelist', 'file,pipe', '-show_streams', '-show_format',
            '-show_frames', '-show_entries',
            'stream=codec_type,codec_name,width,height,pix_fmt,r_frame_rate,avg_frame_rate:format=format_name,duration:frame=best_effort_timestamp_time,width,height',
            '-of', 'json', str(path)]
    p = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=timeout)
    if p.stderr:
        raise ValueError('media decode diagnostics present')
    return json.loads(p.stdout)


def validate(doc, profile, seconds):
    w,h,fps = profile
    streams = doc['streams']
    if len(streams) != 1:
        raise ValueError('expected one video stream')
    s = streams[0]
    if (s['codec_type'],s['codec_name'],s['width'],s['height'],s['pix_fmt']) != ('video','vp9',w,h,'yuv420p'):
        raise ValueError('unexpected media profile')
    if any(Fraction(s[k]) != fps for k in ('r_frame_rate','avg_frame_rate')):
        raise ValueError('unexpected fps')
    fmt = doc['format']
    duration = float(fmt['duration'])
    if 'webm' not in fmt['format_name'].split(',') or not math.isfinite(duration) or abs(duration-seconds) > .02:
        raise ValueError('unexpected container or duration')
    frames = doc['frames']
    if len(frames) != fps*seconds:
        raise ValueError('unexpected decoded frame count')
    prev = -1.0
    for i,frame in enumerate(frames):
        pts = float(frame['best_effort_timestamp_time'])
        if (frame['width'],frame['height']) != (w,h) or not math.isfinite(pts) or pts <= prev or abs(pts-i/fps) > .0015:
            raise ValueError('unexpected decoded dimensions or cadence')
        prev = pts
    return {'width':w,'height':h,'fps':fps,'durationSeconds':seconds,'decodedFrames':len(frames)}


def encode_command(ffmpeg, source, output, profile, seconds):
    w,h,fps = profile
    return [str(ffmpeg), '-hide_banner','-v','error','-xerror','-nostdin','-n',
            '-hwaccel','none','-threads','2','-protocol_whitelist','file,pipe','-i',str(source),'-map','0:v:0','-an','-sn','-dn',
            '-map_metadata','-1','-filter_threads','1','-vf',f'scale={w}:{h}:flags=lanczos,fps={fps}',
            '-c:v','libvpx-vp9','-pix_fmt','yuv420p','-b:v','0','-crf','25',
            '-deadline','realtime','-cpu-used','8','-row-mt','1','-threads','2',
            '-frames:v',str(fps*seconds),'-fs',str(MAX_BYTES),'-f','webm',str(output)]


def derive(queue, scene_id, source, approval, output, profile, *, ffmpeg='ffmpeg', ffprobe='ffprobe', timeout=600):
    """Produce a review-only derivative of a digest-pinned approved master.

    This is not a replacement for release_gate.certify or human visual review.
    Caller must explicitly invoke it; it never edits settings, queue or approval.
    """
    profile = tuple(profile)
    if profile not in PROFILES or any(type(x) is not int for x in profile):
        raise ValueError('unsupported playback profile')
    if type(timeout) is not int or not 1 <= timeout <= 600:
        raise ValueError('invalid per-process timeout')
    source, output = Path(source).absolute(), Path(output).absolute()
    if source.is_symlink() or not source.is_file() or source.stat().st_size > MAX_BYTES:
        raise ValueError('invalid or oversized source')
    if not output.name.endswith('-PLAYBACK-CANDIDATE.webm'):
        raise ValueError('explicit candidate output suffix required')
    report_path = output.with_suffix('.json')
    require_new_paths((output, report_path))
    admitted = admit_approved_media(queue, scene_id, source, approval)
    expected = admitted['sha256']
    ram = available_ram()
    if ram is None or ram < max(2*1024**3, MIN_RAM[profile]):
        raise RuntimeError('insufficient or unknown RAM for derivation')
    output.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(output.parent).free < 2*1024**3:
        raise RuntimeError('insufficient free disk space')
    with tempfile.TemporaryDirectory(prefix='.opsis-playback-', dir=output.parent) as tmp:
        snapshot = Path(tmp)/'source.webm'
        # Copy at most the permitted source size; pin the actual encoded input.
        with source.open('rb') as f, snapshot.open('xb') as out:
            remaining = MAX_BYTES + 1
            while remaining:
                data = f.read(min(1024*1024, remaining))
                if not data:
                    break
                out.write(data)
                remaining -= len(data)
        if snapshot.stat().st_size > MAX_BYTES or digest(snapshot) != expected:
            raise ValueError('source snapshot differs from approval')
        doc = probe(snapshot, ffprobe, timeout)
        s = doc['streams'][0]
        master = (s['width'],s['height'],60)
        if master not in ((1920,1080,60),(3840,2160,60)):
            raise ValueError('invalid production master size')
        duration = float(doc['format']['duration'])
        if not math.isfinite(duration) or not 29.98 <= duration <= 60.02:
            raise ValueError('invalid master duration')
        seconds = round(duration)
        validate(doc, master, seconds)
        if profile == master:
            raise ValueError('master already matches requested profile')
        del doc
        stage = Path(tmp)/'variant.webm'
        subprocess.run(encode_command(ffmpeg,snapshot,stage,profile,seconds), stdin=subprocess.DEVNULL, check=True, timeout=timeout)
        if not 0 < stage.stat().st_size < MAX_BYTES:
            raise ValueError('candidate size limit reached')
        report = validate(probe(stage,ffprobe,timeout),profile,seconds)
        if digest(source) != expected or admit_approved_media(queue,scene_id,source,approval)['sha256'] != expected:
            raise ValueError('canonical source changed during derivation')
        report.update(schema=1,sceneId=scene_id,sourceSHA256=expected,mediaSHA256=digest(stage),
                      sourceApprovalVerified=True,approved=False,productionEligible=False,
                      installerEligible=False,nativePlaybackCertified=False,manualVisualReviewRequired=True,
                      settingsWritten=False,encoder='libvpx-vp9',gpuRequired=False)
        meta = Path(tmp)/'report.json'
        meta.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        publish_outputs(((stage,output),(meta,report_path)))
        return report


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('queue','source','approval','output'):
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--scene',required=True)
    p.add_argument('--profile',nargs=3,type=int,required=True,metavar=('W','H','FPS'))
    p.add_argument('--timeout',type=int,default=600)
    a = p.parse_args()
    print(json.dumps(derive(a.queue,a.scene,a.source,json.loads(a.approval.read_text(encoding='utf-8')),
                            a.output,a.profile,timeout=a.timeout),indent=2))
