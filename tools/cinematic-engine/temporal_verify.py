"""Full-decode temporal screening of a rendered wallpaper candidate. Standard library plus ffmpeg/ffprobe.

Every frame is decoded twice: at native size (framemd5, exact identity) and as a small area-scaled
YUV420P stream (seam, jumps, anchor drift, repeated segments). A PASS is technical screening only:
it is never visual approval, rights clearance or production admission.
"""
import argparse, hashlib, json, math, operator, shutil, subprocess, sys, tempfile
from pathlib import Path

try:
    import numpy as _np  # Optional acceleration; exact integer arithmetic.
except ImportError:
    _np = None

THUMB = (160, 90)
LIMITS = {
    "noMotionExcursion": 0.02,   # max MAE from frame 0 below this: a still image
    "seamFloor": 1.0,            # 8-bit levels; seam may not exceed max(floor, factor * p99 adjacent)
    "seamFactor": 2.0,
    "jumpFloor": 3.0,            # internal step may not exceed max(floor, factor * median adjacent)
    "jumpFactor": 6.0,
    "lumaStep": 4.0,             # frame-to-frame mean luma step (flicker / exposure pop)
    "anchorDrift": 1.5,          # masked static pixels versus frame 0
    "repeatRatio": 0.35,         # d(P) versus d(P +/- half a second)
    "cadenceSeconds": 0.0011,
}

class VerificationError(ValueError):
    """The media could not be fully decoded or measured; never a pass."""

def _tool(name):
    path = shutil.which(name)
    if not path:
        raise VerificationError(f"BLOCKED: {name} not found on PATH")
    return path

def _run(cmd, timeout):
    r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
    if r.returncode:
        raise VerificationError("decode/probe failed: " + r.stderr.decode("utf-8", "replace")[-600:])
    return r.stdout

def probe(path, timeout=1800):
    return json.loads(_run([_tool("ffprobe"), "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)], timeout))

def timestamps(path, timeout=1800):
    doc = json.loads(_run([_tool("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_frames",
                           "-show_entries", "frame=best_effort_timestamp_time", "-of", "json", str(path)], timeout))
    return [float(f["best_effort_timestamp_time"]) for f in doc["frames"]]

def frame_hashes(path, timeout=3600):
    out = _run([_tool("ffmpeg"), "-v", "error", "-xerror", "-nostdin", "-i", str(path), "-map", "0:v:0",
                "-fps_mode", "passthrough", "-f", "framemd5", "-"], timeout)
    return [line.rsplit(",", 1)[1].strip() for line in out.decode("ascii").splitlines() if line and not line.startswith("#")]

def _small_frames(path, size, filters, pix_fmt, frame_bytes, timeout):
    with tempfile.TemporaryDirectory(prefix="opsis-temporal-") as tmp:
        raw = Path(tmp) / "frames.raw"
        _run([_tool("ffmpeg"), "-v", "error", "-xerror", "-nostdin", "-i", str(path), "-map", "0:v:0",
              "-fps_mode", "passthrough", "-vf", filters.format(w=size[0], h=size[1]), "-pix_fmt", pix_fmt,
              "-f", "rawvideo", str(raw)], timeout)
        data = raw.read_bytes()
    if not data or len(data) % frame_bytes:
        raise VerificationError("truncated analysis stream")
    return [data[i:i + frame_bytes] for i in range(0, len(data), frame_bytes)]

def thumbnails(path, size=THUMB, timeout=3600):
    return _small_frames(path, size, "scale={w}:{h}:flags=area,format=yuv420p", "yuv420p", size[0] * size[1] * 3 // 2, timeout)

def anchor_indices(mask_path, size=THUMB):
    """White (>= 250 after area scaling) mask pixels are declared static anchors."""
    frames = _small_frames(mask_path, size, "scale={w}:{h}:flags=area,format=gray", "gray", size[0] * size[1], 120)
    found = [i for i, v in enumerate(frames[0]) if v >= 250]
    if not found:
        raise VerificationError("anchor mask selects no pixels")
    return found

def mae(a, b):
    if len(a) != len(b) or not a:
        raise VerificationError("frame size mismatch")
    if _np is not None and isinstance(a, bytes) and isinstance(b, bytes):
        delta = _np.subtract(_np.frombuffer(a, dtype=_np.uint8), _np.frombuffer(b, dtype=_np.uint8), dtype=_np.int16)
        return int(_np.abs(delta).sum(dtype=_np.int64)) / len(a)
    return sum(map(abs, map(operator.sub, a, b))) / len(a)

def _percentile(values, q):
    s = sorted(values)
    return s[min(len(s) - 1, max(0, math.ceil(q * len(s)) - 1))]

def _offset_difference(frames, offset, samples=None):
    count = len(frames) - offset
    if samples is None or samples >= count:
        picks = range(count)
    else:
        picks = sorted({int(k * count / samples) for k in range(samples)})
    values = [mae(frames[i], frames[i + offset]) for i in picks]
    return sum(values) / len(values)

def repeated_period(frames, hashes, fps, limits=LIMITS):
    """Smallest exact period (>= 1 frame), or near period (>= 1 s), up to half the clip.

    Exact: every native-size frame hash repeats. Near: the scaled difference at offset P is a sharp
    local minimum against P +/- 0.5 s (survives lossy re-encoding when motion exceeds codec noise).
    Smooth non-repeating motion has d(P - 0.5 s) < d(P) and therefore cannot match.
    """
    n = len(frames)
    if len(set(hashes)) > 1:
        for p in range(1, n // 2 + 1):
            if hashes[p] == hashes[0] and hashes[p:] == hashes[:-p]:
                return {"frames": p, "seconds": p / fps, "kind": "exact"}
    delta = max(1, fps // 2)
    last = min(n // 2, n - delta - 1)
    if last < fps:
        return None
    cache = {p: _offset_difference(frames, p, 24) for p in range(fps - delta, last + delta + 1)}
    for p in range(fps, last + 1):
        around = min(cache[p - delta], cache[p + delta])
        if around > limits["noMotionExcursion"] and cache[p] <= limits["repeatRatio"] * around:
            # Offsets next to the true period also dip; keep the deepest point of this dip.
            p = min(range(p, min(last, p + delta) + 1), key=lambda q: _offset_difference(frames, q))
            full = _offset_difference(frames, p)
            neighbours = min(_offset_difference(frames, p - delta), _offset_difference(frames, p + delta))
            if full <= limits["repeatRatio"] * neighbours:
                return {"frames": p, "seconds": p / fps, "kind": "near", "meanDifference": full, "neighbourDifference": neighbours}
    return None

def mirrored_period(hashes, fps):
    """Detect exact whole-loop temporal reflection, including a rotated seam.

    This is decoded-frame symmetry, not proof of how the source was authored.
    A near-symmetric lossy clip still needs separate visual review.
    """
    n = len(hashes)
    if n < 4 or len(set(hashes)) < 2:
        return None
    for axis, value in enumerate(hashes):
        if value == hashes[0] and all(hashes[i] == hashes[(axis - i) % n] for i in range(n)):
            fixed = sum((2 * i - axis) % n == 0 for i in range(n))
            bound = (n + fixed) // 2
            return {"kind": "exact-cyclic-reflection", "axisFrame": axis,
                    "uniqueFrameUpperBound": bound, "uniqueSecondsUpperBound": bound / fps}
    return None

def evaluate(frames, hashes, fps, anchors=None, size=THUMB, limits=LIMITS):
    n = len(frames)
    if n != len(hashes) or n < 3:
        raise VerificationError("decoder frame count mismatch or clip too short")
    adjacent = [mae(frames[i], frames[i + 1]) for i in range(n - 1)]
    seam = mae(frames[-1], frames[0])
    median, p99 = _percentile(adjacent, .5), _percentile(adjacent, .99)
    excursion = max(mae(frames[0], f) for f in frames[1:])
    seam_limit = max(limits["seamFloor"], limits["seamFactor"] * p99)
    jump_limit = max(limits["jumpFloor"], limits["jumpFactor"] * median)
    jumps = [{"afterFrame": i, "difference": d} for i, d in enumerate(adjacent) if d > jump_limit]
    luma_size = size[0] * size[1]
    luma = [sum(f[:luma_size]) / luma_size for f in frames]
    steps = [abs(luma[(i + 1) % n] - luma[i]) for i in range(n)]
    run = longest = 1
    for i in range(1, n):
        run = run + 1 if hashes[i] == hashes[i - 1] else 1
        longest = max(longest, run)
    repeat = repeated_period(frames, hashes, fps, limits) if excursion >= limits["noMotionExcursion"] else None
    mirror = mirrored_period(hashes, fps) if excursion >= limits["noMotionExcursion"] else None
    unique = repeat["seconds"] if repeat else n / fps
    if mirror:
        unique = min(unique, mirror["uniqueSecondsUpperBound"])
    result = {
        "decodedFrames": n, "distinctNativeFrames": len(set(hashes)),
        "adjacentMedian": median, "adjacentP99": p99, "adjacentMax": max(adjacent),
        "seamDifference": seam, "seamLimit": seam_limit, "jumpLimit": jump_limit,
        "jumps": jumps[:32], "jumpCount": len(jumps), "maxExcursionFromStart": excursion,
        "meanLumaFirst": luma[0], "meanLumaRange": max(luma) - min(luma), "maxLumaStep": max(steps),
        "longestIdenticalRunFrames": longest, "repeat": repeat,
        "uniqueSeconds": unique, "mirrored": mirror,
    }
    failures = []
    if excursion < limits["noMotionExcursion"]: failures.append("NO_MOTION")
    if seam > seam_limit: failures.append("LOOP_SEAM")
    if jumps: failures.append("INTERNAL_JUMP")
    if max(steps) > limits["lumaStep"]: failures.append("LUMA_STEP")
    if longest > fps: failures.append("FROZEN_SEGMENT")
    if repeat: failures.append("REPEATED_SEGMENT")
    if mirror: failures.append("MIRRORED_LOOP")
    if anchors is not None:
        reference = bytes(frames[0][i] for i in anchors)
        drift = max(mae(reference, bytes(f[i] for i in anchors)) for f in frames[1:])
        result.update(anchorPixels=len(anchors), maxAnchorDrift=drift)
        if drift > limits["anchorDrift"]: failures.append("ANCHOR_DRIFT")
    result["failures"] = failures
    return result

def motion_field_period(spec, duration):
    """Analytic content period of motion_fields layers.

    MotionField blends two phases offset by half a cycle with sin^2 / cos^2 weights, so
    sample(p + 0.5) equals sample(p): one declared cycle holds the same content twice.
    """
    layers = spec.get("layers", [])
    cycles = [x.get("cycles", 1) for x in layers if x.get("mode") == "motion_fields"]
    if not cycles:
        return None
    if any(type(c) is not int or not 1 <= c <= 30 for c in cycles):
        raise VerificationError("invalid cycles")
    # A layer with second_half_scale < 1 has content period of one full cycle; scale 1 (legacy) repeats every half cycle.
    full = [x.get("cycles", 1) * (1 if 0 < x.get("second_half_scale", 1.0) < 1 else 2) for x in layers if x.get("mode") == "motion_fields"]
    period = duration / math.gcd(*full)
    only = len(cycles) == len(layers)
    return {"motionFieldUniqueSeconds": period, "wholeRecipeUniqueSeconds": period if only else None,
            "otherLayersPresent": not only}

def analyze(path, width, height, fps, seconds, codec="vp9", anchor_mask=None, size=THUMB):
    if any(type(x) is not int or x <= 0 for x in (width, height, fps, seconds)) or fps * seconds > 3600:
        raise VerificationError("invalid expectation; at most 3600 frames")
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise VerificationError("media must be a regular file")
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    info = probe(path)
    streams = info["streams"]
    failures = []
    video = [s for s in streams if s.get("codec_type") == "video"]
    if len(video) != 1:
        raise VerificationError("expected exactly one video stream")
    s = video[0]
    if len(streams) != 1: failures.append("EXTRA_STREAMS")
    if s.get("codec_name") != codec: failures.append("CODEC")
    if (s.get("width"), s.get("height")) != (width, height): failures.append("DIMENSIONS")
    if s.get("pix_fmt") != "yuv420p": failures.append("PIXEL_FORMAT")
    if s.get("r_frame_rate") != f"{fps}/1": failures.append("FRAME_RATE")
    expected = fps * seconds
    pts = timestamps(path)
    hashes = frame_hashes(path)
    frames = thumbnails(path, size)
    if not len(pts) == len(hashes) == len(frames):
        raise VerificationError(f"decoders disagree on frame count: {len(pts)}/{len(hashes)}/{len(frames)}")
    if len(hashes) != expected: failures.append("FRAME_COUNT")
    if not pts or any(not math.isfinite(t) for t in pts):
        raise VerificationError("missing or nonfinite timestamps")
    error = max(abs(t - i / fps) for i, t in enumerate(pts))
    if error > LIMITS["cadenceSeconds"] or any(b <= a for a, b in zip(pts, pts[1:])): failures.append("CADENCE")
    actual_duration = float(info["format"]["duration"])
    if not math.isfinite(actual_duration) or abs(actual_duration - seconds) > .02: failures.append("DURATION")
    anchors = None if anchor_mask is None else anchor_indices(anchor_mask, size)
    metrics = evaluate(frames, hashes, fps, anchors, size)
    failures += metrics.pop("failures")
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != digest:
            raise VerificationError("media changed during verification")
    return {
        "schema": 1, "mediaSHA256": digest, "bytes": path.stat().st_size,
        "expected": {"codec": codec, "width": width, "height": height, "fps": fps, "seconds": seconds, "frames": expected},
        "maxTimestampErrorSeconds": error,
        "nativeFrameStreamSHA256": hashlib.sha256("\n".join(hashes).encode()).hexdigest(),
        "analysisSize": list(size), "limits": LIMITS, "metrics": metrics,
        "technicalVerdict": "FAIL" if failures else "PASS", "failures": failures,
        "manualVisualReviewRequired": True, "approved": False, "installerEligible": False,
    }

def compare(first, second):
    """Determinism check of two renders: identical decoded native frame streams (containers may differ)."""
    a, b = frame_hashes(first), frame_hashes(second)
    differing = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
    same = len(a) == len(b) and not differing and bool(a)
    return {"schema": 1, "frames": [len(a), len(b)], "identicalDecodedFrames": same,
            "firstDifferingFrame": differing[0] if differing else None, "differingFrames": len(differing)}

def _write_new(path, doc):
    with Path(path).open("x", encoding="utf-8") as f:
        json.dump(doc, f, indent=2); f.write("\n")

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    v = sub.add_parser("verify")
    v.add_argument("media", type=Path)
    for name in ("width", "height", "fps", "seconds"):
        v.add_argument("--" + name, type=int, required=True)
    v.add_argument("--codec", default="vp9")
    v.add_argument("--anchor-mask", type=Path)
    v.add_argument("--report", type=Path)
    c = sub.add_parser("compare")
    c.add_argument("first", type=Path); c.add_argument("second", type=Path); c.add_argument("--report", type=Path)
    a = p.parse_args(argv)
    try:
        if a.report and (a.report.exists() or a.report.is_symlink()):
            raise VerificationError("refusing to overwrite report")
        if a.command == "verify":
            if min(a.width, a.height, a.fps, a.seconds) <= 0 or a.fps * a.seconds > 3600:
                raise VerificationError("invalid expectation; at most 3600 frames")
            doc = analyze(a.media, a.width, a.height, a.fps, a.seconds, a.codec, a.anchor_mask)
            ok = doc["technicalVerdict"] == "PASS"
        else:
            doc = compare(a.first, a.second); ok = doc["identicalDecodedFrames"]
    except (VerificationError, subprocess.TimeoutExpired, OSError) as e:
        print(("BLOCKED: " if str(e).startswith("BLOCKED") else "ERROR: ") + str(e).removeprefix("BLOCKED: "))
        return 2
    if a.report:
        _write_new(a.report, doc)
    print(json.dumps(doc, indent=2))
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
