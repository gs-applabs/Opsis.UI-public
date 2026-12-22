"""Bounded shot-review contact sheet from an exact, temporally screened video.

Diagnostic only; sampled stills cannot establish continuous visual approval.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw
from review_migration import plain
from safe_runner import publish_outputs, require_new_paths

TILE = (384, 216)


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def build(media, report_path, output):
    media, report_path, output = map(plain, (media, report_path, output))
    sidecar = output.with_suffix('.json')
    if output.suffix.lower() != '.png' or media.suffix.lower() != '.webm':
        raise ValueError('expected WebM input and PNG contact sheet')
    require_new_paths((output, sidecar))
    if not output.parent.is_dir() or not media.is_file() or not report_path.is_file():
        raise ValueError('regular inputs and existing output parent required')
    if not 0 < media.stat().st_size <= 512 * 1024**2 or not 0 < report_path.stat().st_size <= 1024**2:
        raise ValueError('review input byte budget')
    raw = report_path.read_bytes()
    report = json.loads(raw)
    expected = report['expected']
    w, h, fps, seconds, count = (expected[k] for k in ('width', 'height', 'fps', 'seconds', 'frames'))
    if (any(type(v) is not int for v in (w, h, fps, seconds, count)) or
            not (2 <= w <= 3840 and 2 <= h <= 2160 and 1 <= fps <= 60 and 9 <= count <= 3600) or
            count != fps * seconds or report['metrics']['decodedFrames'] != count):
        raise ValueError('unsupported or inconsistent review profile')
    verdict, failures = report['technicalVerdict'], report['failures']
    if verdict not in ('PASS', 'FAIL') or not isinstance(failures, list) or (verdict == 'PASS') != (failures == []):
        raise ValueError('inconsistent temporal verdict')
    unique = report['metrics']['uniqueSeconds']
    if type(unique) not in (int, float) or not math.isfinite(unique) or not 0 < unique <= seconds:
        raise ValueError('invalid measured duration')
    media_sha = digest(media)
    if media_sha != report['mediaSHA256'] or media.stat().st_size != report['bytes']:
        raise ValueError('media differs from temporal report')
    report_sha = hashlib.sha256(raw).hexdigest()
    tool = shutil.which('ffmpeg')
    if not tool:
        raise RuntimeError('FFmpeg unavailable')
    picks = [round((count - 1) * i / 8) for i in range(9)]
    select = '+'.join(f'eq(n\\,{i})' for i in picks)
    tw, th = TILE
    vf = f'select={select},scale={tw}:{th}:force_original_aspect_ratio=decrease,pad={tw}:{th}:(ow-iw)/2:(oh-ih)/2'
    data = subprocess.run([tool, '-v', 'error', '-xerror', '-nostdin', '-threads', '2', '-filter_threads', '1',
                           '-i', str(media), '-map', '0:v:0', '-vf', vf, '-fps_mode', 'passthrough',
                           '-an', '-sn', '-dn', '-frames:v', str(len(picks)), '-pix_fmt', 'rgb24',
                           '-threads', '1', '-f', 'rawvideo', 'pipe:1'], check=True, capture_output=True, timeout=600).stdout
    stride = tw * th * 3
    if len(data) != len(picks) * stride or digest(media) != media_sha or digest(report_path) != report_sha:
        raise ValueError('sample decode mismatch or input changed')
    gap, header, label, footer = 12, 72, 22, 38
    cell_h = th + label
    sheet = Image.new('RGB', (3*tw+4*gap, header+3*(cell_h+gap)+footer), '#171b24')
    draw = ImageDraw.Draw(sheet)
    draw.text((gap, 12), f'OPSIS CINEMATIC | SHOT REVIEW | {w} x {h} / {fps} fps / {seconds} s', fill='white')
    draw.text((gap, 32), f'Temporal {verdict} | measured unique {unique:g} s | {count} decoded frames', fill='#b9c9df')
    draw.text((gap, 50), 'Review only - not visual approval or installer admission', fill='#e9bf85')
    samples = []
    for i, index in enumerate(picks):
        frame = data[i*stride:(i+1)*stride]
        x = gap + (i % 3)*(tw+gap)
        y = header + (i // 3)*(cell_h+gap)
        draw.text((x, y), f'Frame {index:04d} | nominal {index/fps:.3f} s', fill='white')
        sheet.paste(Image.frombytes('RGB', TILE, frame), (x, y+label))
        samples.append({'frame': index, 'nominalSeconds': index/fps, 'sampleRGBSHA256': hashlib.sha256(frame).hexdigest()})
    draw.text((gap, sheet.height-footer+8), f'Media SHA256: {media_sha}', fill='#b9c9df')
    with TemporaryDirectory(prefix='.opsis-shot-', dir=output.parent) as tmp:
        png, receipt = Path(tmp)/'sheet.png', Path(tmp)/'sheet.json'
        sheet.save(png, format='PNG')
        doc = {'schema': 1, 'mediaSHA256': media_sha, 'temporalReportSHA256': report_sha,
               'sheetSHA256': digest(png), 'expected': expected, 'technicalVerdict': verdict,
               'failures': failures, 'samples': samples, 'tileSize': list(TILE),
               'manualVisualReviewRequired': True, 'approved': False, 'installerEligible': False}
        receipt.write_text(json.dumps(doc, indent=2)+'\n', encoding='utf-8')
        publish_outputs(((png, output), (receipt, sidecar)))
    return doc


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--media', type=Path, required=True)
    p.add_argument('--report', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    print(json.dumps(build(a.media, a.report, a.output), indent=2))
