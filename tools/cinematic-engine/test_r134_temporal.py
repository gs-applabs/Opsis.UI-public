"""Real ffmpeg encode/decode of deterministic synthetic clips; standard library only."""
import importlib.util, math, subprocess, sys, tempfile, types, unittest
from pathlib import Path
from unittest import mock
import temporal_verify as tv
from render_receipt import build_receipt

W, H, FPS, SECONDS = 160, 90, 20, 8
N = FPS * SECONDS
BASE = bytes((40 + (x * 7 + y * 13) % 90) for y in range(H) for x in range(W))

def blob_frame(angle, gain=0):
    """Static textured background with one soft disc orbiting; left 30 columns stay static."""
    cx, cy = 95 + 30 * math.cos(angle), 45 + 25 * math.sin(angle)
    a = bytearray(BASE)
    for y in range(max(0, int(cy) - 12), min(H, int(cy) + 13)):
        for x in range(max(0, int(cx) - 12), min(W, int(cx) + 13)):
            d = math.hypot(x - cx, y - cy)
            if d < 12:
                a[y * W + x] = min(255, int(a[y * W + x] + 110 * (1 - d / 12)))
    if gain:
        a = bytearray(min(255, v + gain) for v in a)
    return bytes(a)

def encode(path, frames, lossless=True):
    cmd = ["ffmpeg", "-v", "error", "-n", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-an", "-c:v", "libvpx-vp9", "-pix_fmt", "yuv420p", "-deadline", "realtime", "-cpu-used", "8",
           "-threads", "2", "-g", str(FPS * 2)]
    cmd += ["-lossless", "1"] if lossless else ["-b:v", "0", "-crf", "30"]
    subprocess.run(cmd + [str(path)], input=b"".join(frames), check=True, timeout=300)
    return path

def orbit(turns, i):
    return blob_frame(2 * math.pi * turns * i / N)

class TemporalVerificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); cls.root = Path(cls.tmp.name)
        cls.good = encode(cls.root / "good.webm", [orbit(1, i) for i in range(N)])
        cls.good_report = tv.analyze(cls.good, W, H, FPS, SECONDS)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def check(self, name, frames, lossless=True):
        return tv.analyze(encode(self.root / name, frames, lossless), W, H, FPS, SECONDS)

    def test_seamless_unique_clip_passes_without_approval(self):
        r = self.good_report
        self.assertEqual(r["failures"], [])
        self.assertEqual(r["metrics"]["decodedFrames"], N)
        self.assertEqual(r["metrics"]["uniqueSeconds"], SECONDS)
        self.assertFalse(r["approved"]); self.assertFalse(r["installerEligible"]); self.assertTrue(r["manualVisualReviewRequired"])

    def test_lossy_seamless_clip_passes(self):
        self.assertEqual(self.check("lossy.webm", [orbit(1, i) for i in range(N)], False)["failures"], [])

    def test_repeated_short_clip_detected_exact_and_lossy(self):
        for name, lossless in (("repeat.webm", True), ("repeat-lossy.webm", False)):
            r = self.check(name, [orbit(2, i % (N // 2)) for i in range(N)], lossless)
            self.assertIn("REPEATED_SEGMENT", r["failures"])
            self.assertEqual(r["metrics"]["uniqueSeconds"], SECONDS / 2)

    def test_open_loop_seam_detected(self):
        frames = [blob_frame(math.pi * i / N) for i in range(N)]
        self.assertIn("LOOP_SEAM", self.check("open.webm", frames)["failures"])

    def test_internal_segment_jump_and_luma_step_detected(self):
        frames = [orbit(1, i) if not N // 4 <= i < N // 2 else blob_frame(2 * math.pi * i / N, 30) for i in range(N)]
        r = self.check("jump.webm", frames)
        self.assertIn("INTERNAL_JUMP", r["failures"]); self.assertIn("LUMA_STEP", r["failures"])
        self.assertEqual([j["afterFrame"] for j in r["metrics"]["jumps"]], [N // 4 - 1, N // 2 - 1])

    def test_still_and_frozen_detected(self):
        self.assertIn("NO_MOTION", self.check("still.webm", [orbit(1, 0)] * N)["failures"])
        frames = [orbit(1, 40 if 40 <= i < 80 else i) for i in range(N)]
        self.assertIn("FROZEN_SEGMENT", self.check("frozen.webm", frames)["failures"])

    def test_anchor_drift(self):
        def mask(name, first, last):
            p = self.root / name
            p.write_bytes(b"P5\n160 90\n255\n" + bytes(255 if first <= x < last else 0 for _ in range(H) for x in range(W)))
            return p
        r = tv.analyze(self.good, W, H, FPS, SECONDS, anchor_mask=mask("static.pgm", 0, 30))
        self.assertEqual(r["failures"], [])
        r = tv.analyze(self.good, W, H, FPS, SECONDS, anchor_mask=mask("moving.pgm", 110, 140))
        self.assertIn("ANCHOR_DRIFT", r["failures"])
        with self.assertRaises(tv.VerificationError):
            tv.analyze(self.good, W, H, FPS, SECONDS, anchor_mask=mask("empty.pgm", 0, 0))

    def test_contract_mismatch_and_corruption_never_pass(self):
        r = tv.analyze(self.good, 320, H, 60, SECONDS)
        for code in ("DIMENSIONS", "FRAME_RATE", "FRAME_COUNT", "CADENCE"):
            self.assertIn(code, r["failures"])
        broken = self.root / "broken.webm"; broken.write_bytes(self.good.read_bytes()[:self.good.stat().st_size // 2])
        try:
            r = tv.analyze(broken, W, H, FPS, SECONDS)
        except tv.VerificationError:
            return
        self.assertEqual(r["technicalVerdict"], "FAIL")

    def test_determinism_compare(self):
        again = encode(self.root / "again.webm", [orbit(1, i) for i in range(N)])
        self.assertTrue(tv.compare(self.good, again)["identicalDecodedFrames"])
        other = encode(self.root / "other.webm", [orbit(1, i if i != 7 else 9) for i in range(N)])
        r = tv.compare(self.good, other)
        self.assertFalse(r["identicalDecodedFrames"]); self.assertEqual(r["firstDifferingFrame"], 7)

    def test_cli_exit_codes_and_no_clobber(self):
        report = self.root / "cli.json"
        args = [sys.executable, "-B", tv.__file__, "verify", str(self.good), "--width", str(W), "--height", str(H),
                "--fps", str(FPS), "--seconds", str(SECONDS), "--report", str(report)]
        self.assertEqual(subprocess.run(args, capture_output=True, timeout=300).returncode, 0)
        before = report.read_bytes()
        self.assertEqual(subprocess.run(args, capture_output=True, timeout=300).returncode, 2)
        self.assertEqual(report.read_bytes(), before)

    def provenance(self, **changes):
        doc = dict(nativeWidth=W, nativeHeight=H, nativeFps=FPS, upscaler=None, interpolator=None, aiModel=None,
                   claimedUniqueSeconds=SECONDS, sources=[dict(sha256="a" * 64, license="synthetic", rights="pending")])
        doc.update(changes); return doc

    def test_receipt_contract(self):
        r = build_receipt(self.good_report, self.good, self.provenance())
        self.assertEqual((r["resolutionProvenance"], r["frameRateProvenance"]), ("native", "native"))
        self.assertTrue(r["declaredRightsPending"]); self.assertFalse(r["approved"]); self.assertFalse(r["installerEligible"])
        tool = dict(name="bicubic", revision="1", license="n/a")
        self.assertEqual(build_receipt(self.good_report, self.good, self.provenance(nativeWidth=80, upscaler=tool))["resolutionProvenance"], "reconstructed")
        for bad in (dict(nativeWidth=80), dict(upscaler=tool), dict(nativeFps=10), dict(claimedUniqueSeconds=SECONDS * 2), dict(sources=[])):
            with self.assertRaises(ValueError):
                build_receipt(self.good_report, self.good, self.provenance(**bad))
        with self.assertRaises(ValueError):
            build_receipt(dict(self.good_report, technicalVerdict="FAIL", failures=["LOOP_SEAM"]), self.good, self.provenance())
        other = self.root / "tampered.webm"; other.write_bytes(self.good.read_bytes() + b"x")
        with self.assertRaises(ValueError):
            build_receipt(self.good_report, other, self.provenance())

class _Value(float):
    """Scalar stand-in for the few array operations MotionField.sample performs."""
    def __getitem__(self, key): return self
    def astype(self, kind): return self
    def clip(self, low, high): return _Value(min(high, max(low, self)))
    def _op(name):
        def run(self, other): return _Value(getattr(float, name)(self, float(other)))
        return run
    __add__ = _op("__add__"); __radd__ = _op("__radd__"); __sub__ = _op("__sub__"); __rsub__ = _op("__rsub__")
    __mul__ = _op("__mul__"); __rmul__ = _op("__rmul__")

class MotionPeriodTests(unittest.TestCase):
    def load_actual_sample(self):
        """Run the real motion_fields.py source with scalar stubs, so no NumPy or OpenCV is needed."""
        numpy = types.ModuleType("numpy"); numpy.rint = lambda v: v; numpy.uint8 = "uint8"; numpy.float32 = "float32"
        cv = types.ModuleType("cv2"); cv.INTER_LINEAR = cv.BORDER_REFLECT_101 = 0; cv.BORDER_CONSTANT = 1
        cv.remap = lambda src, x, y, interpolation, borderMode: _Value(1 if borderMode == 1 else 100 + 50 * math.sin(x * .9) + x * x)
        spec = importlib.util.spec_from_file_location("motion_fields_stubbed", Path(tv.__file__).with_name("motion_fields.py"))
        module = importlib.util.module_from_spec(spec)
        with mock.patch.dict(sys.modules, {"numpy": numpy, "cv2": cv}):
            spec.loader.exec_module(module)
        field = object.__new__(module.MotionField)
        field.plate = None; field.x = _Value(3); field.y = _Value(0); field.flow = _Value(2.5)
        field.base = _Value(40); field.mask = _Value(1); field.second_half_scale = 1.0
        return field

    def test_actual_motion_field_repeats_every_half_cycle(self):
        field = self.load_actual_sample()
        values = [float(field.sample(i / 40)) for i in range(40)]
        for i in range(20):
            self.assertAlmostEqual(values[i], values[i + 20], places=7)
        self.assertGreater(max(values) - min(values), .5)

    def test_declared_period(self):
        layer = lambda c: dict(mode="motion_fields", cycles=c)
        self.assertEqual(tv.motion_field_period(dict(layers=[layer(1), layer(3)]), 30)["wholeRecipeUniqueSeconds"], 15)
        self.assertEqual(tv.motion_field_period(dict(layers=[layer(2), layer(4)]), 60)["wholeRecipeUniqueSeconds"], 15)
        mixed = tv.motion_field_period(dict(layers=[layer(1), dict(mode="rain")]), 30)
        self.assertIsNone(mixed["wholeRecipeUniqueSeconds"])
        self.assertIsNone(tv.motion_field_period(dict(layers=[]), 30))

    def test_two_phase_encode_is_flagged(self):
        def pixel(x, y): return 120 + 70 * math.sin(x * .21 + y * .05) + 35 * math.sin(x * .57)
        def frame(i):
            p = i / N
            w = math.sin(math.pi * p) ** 2
            def row(y):
                return bytes(int(round(pixel(x - (p % 1 - .5) * 14, y) * w + pixel(x - ((p + .5) % 1 - .5) * 14, y) * (1 - w))) for x in range(W))
            return row(0) * H
        with tempfile.TemporaryDirectory() as tmp:
            r = tv.analyze(encode(Path(tmp) / "two-phase.webm", [frame(i) for i in range(N)]), W, H, FPS, SECONDS)
        self.assertIn("REPEATED_SEGMENT", r["failures"])
        self.assertEqual(r["metrics"]["uniqueSeconds"], SECONDS / 2)

if __name__ == "__main__":
    unittest.main()
