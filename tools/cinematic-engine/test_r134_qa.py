"""QA bootstrap contracts: parseable launchers, pinned sources, unchanged guards, reasoned blocks."""
import hashlib, json, os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
ENGINE = Path(__file__).resolve().parent
QA = ENGINE / "qa-r133"
ROOT = ENGINE.parents[1]
sys.path.insert(0, str(QA))
import qa_policy, preflight, ai_worker, qa

GIB = 1024**3

def facts(**changes):
    doc = dict(availableRAMBytes=15260000256, freeDiskBytes=500 * GIB, wslExecutable=True, wanSnapshotPresent=False,
               interpreters=[dict(path="python", version=[3, 12, 0], bits=64, modules={n: n != "torch" for n in preflight.CORE + preflight.AI})],
               ffmpeg=dict(ffmpeg=True, ffprobe=True, vp9=True, av1_amf=True),
               bundles=dict(ltx=False, realesrgan=False, rife=False, sd=False))
    doc.update(changes); return doc

class SourceTests(unittest.TestCase):
    def test_every_powershell_script_parses(self):
        shell = shutil.which("powershell") or shutil.which("pwsh")
        if not shell:
            self.skipTest("no PowerShell on this system")
        for script in sorted(QA.glob("*.ps1")):
            code = ("$t=$null;$e=$null;[void][System.Management.Automation.Language.Parser]::ParseFile($env:OPSIS_PS,[ref]$t,[ref]$e);"
                    "$e|ForEach-Object{$_.Message};exit $e.Count")
            r = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", code], capture_output=True, text=True,
                               timeout=120, env=dict(os.environ, OPSIS_PS=str(script)))
            self.assertEqual(r.returncode, 0, script.name + ": " + r.stdout[:600])

    def test_launcher_has_one_body(self):
        text = (QA / "Start-QA.ps1").read_text(encoding="utf-8")
        self.assertEqual(text.count("exit $exitCode"), 1)
        self.assertIn(r"-match '^\d+$' -and [int]$v -ge 311", text)

    def test_probes_run_under_windows_powershell(self):
        """Windows PowerShell 5.1 drops embedded double quotes from native arguments, so run each probe through it."""
        shell = shutil.which("powershell")
        if not shell:
            self.skipTest("no Windows PowerShell on this system")
        for name, expected in (("probe", "3."), ("coreProbe", "CORE_OK")):
            line = next(l.strip() for l in (QA / "Prepare-Core.ps1").read_text(encoding="utf-8").splitlines()
                        if l.strip().startswith("$" + name + "="))
            if name == "coreProbe":
                line = line.replace("import numpy,cv2,scipy,PIL,wgpu,trimesh; ", "")
            code = line + ";& $env:OPSIS_PY -I -c $" + name + ";exit $LASTEXITCODE"
            r = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", code], capture_output=True, text=True,
                               timeout=120, env=dict(os.environ, OPSIS_PY=sys.executable))
            if name == "probe" and sys.version_info[:2] not in ((3, 11), (3, 12), (3, 13)):
                self.assertIn("AssertionError", r.stderr)
                continue
            self.assertEqual(r.returncode, 0, name + ": " + r.stderr[-600:])
            self.assertTrue(r.stdout.startswith(expected), r.stdout)

    def test_source_manifest_matches_working_bytes(self):
        qa.validate_sources()
        files = json.loads((QA / "source-manifest.json").read_text(encoding="utf-8"))["files"]
        for name in ("qa_policy.py", "preflight.py"):
            self.assertIn("tools/cinematic-engine/qa-r133/" + name, files)
        self.assertIn("tools/cinematic-engine/temporal_verify.py", files)

class GuardTests(unittest.TestCase):
    def test_guards_are_not_lowered(self):
        self.assertEqual((qa_policy.WAN_MIN_AVAILABLE_RAM, qa_policy.WAN_MIN_FREE_VRAM, qa_policy.WAN_MIN_FREE_DISK), (20 * GIB, 8 * GIB, 40 * GIB))
        self.assertEqual(qa_policy.FIXTURE_MIN_AVAILABLE_RAM, {1920: 3 * GIB, 3840: 6 * GIB})

    def test_recorded_physical_ram_stays_blocked_with_numbers(self):
        reasons = qa_policy.wan_host_reasons(15260000256, 500 * GIB, False)
        self.assertEqual(reasons, ["RAM_BELOW_GUARD: available RAM 14.21 GiB, guard 20 GiB, short 5.79 GiB"])
        self.assertTrue(qa_policy.wan_host_reasons(None, None, False)[0].startswith("RAM_UNKNOWN"))
        self.assertEqual(qa_policy.wan_host_reasons(20 * GIB, 40 * GIB, False), [])

    def test_wan_blocks_before_any_dependency_download(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch("resource_guard.available_ram", return_value=14 * GIB):
            with self.assertRaisesRegex(ai_worker.Blocked, "RAM_BELOW_GUARD"):
                ai_worker.wan_admission(Path(tmp))
        source = (QA / "ai_worker.py").read_text(encoding="utf-8")
        self.assertLess(source.index("if mode=='wan':wan_admission(work)"), source.index("p=need_deps(work)"))

    def test_venv_torch_is_not_silently_replaced(self):
        found = lambda name: object() if name == "torch" else None
        with mock.patch.object(ai_worker.importlib.util, "find_spec", found), mock.patch.object(sys, "prefix", "venv"), \
             mock.patch.object(sys, "base_prefix", "base"), mock.patch.object(ai_worker.subprocess, "run") as run:
            with self.assertRaisesRegex(ai_worker.Blocked, "virtual environment"):
                ai_worker.need_deps(Path("unused"))
            run.assert_not_called()

class PreflightTests(unittest.TestCase):
    def test_every_blocked_job_has_a_reason_and_nothing_passes(self):
        doc = preflight.evaluate(facts())
        self.assertNotIn("PASS", [j["status"] for j in doc["jobs"].values()])
        for j in doc["jobs"].values():
            self.assertEqual(j["status"] == "BLOCKED", bool(j["reasons"]))
        self.assertIn("RAM_BELOW_GUARD", doc["jobs"]["wan-inference"]["reasons"][0])
        self.assertEqual(doc["jobs"]["plate-3840-60"]["status"], "PRECONDITIONS_MET")
        self.assertEqual(doc["jobs"]["hummingbird-i2v"]["status"], "BLOCKED")

    def test_missing_tools_are_named(self):
        doc = preflight.evaluate(facts(interpreters=[dict(path="x", error="probe timed out after 60 s")], wslExecutable=False,
                                       ffmpeg=dict(ffmpeg=False, ffprobe=False, vp9=False, av1_amf=False)))
        joined = " ".join(doc["jobs"]["plate-1920-30"]["reasons"] + doc["jobs"]["wan-inference"]["reasons"])
        for code in ("NO_CORE_INTERPRETER", "MISSING_FFMPEG", "MISSING_ENCODER", "NO_ROCM_RUNTIME"):
            self.assertIn(code, joined)

    def test_live_probe_does_not_import_modules(self):
        self.assertNotIn("import torch", preflight.PROBE)
        result = preflight.probe_interpreter(sys.executable)
        self.assertNotIn("error", result)
        self.assertIn("torch", result["modules"])

    def test_blocked_reason_is_extracted(self):
        self.assertEqual(qa_policy.blocked_reason("x\nBLOCKED: first\nBLOCKED: PyTorch missing\n"), "PyTorch missing")
        self.assertIsNone(qa_policy.blocked_reason("all fine"))

class OrchestrationTests(unittest.TestCase):
    """qa.orchestrate with every child process replaced: no interpreter, WSL or GPU is started."""
    def run_quick(self):
        def bounded(cmd, cwd, log, timeout, cpu_only=False):
            Path(log).write_text("BLOCKED: PyTorch missing\n")
            return subprocess.CompletedProcess(cmd, 2, "BLOCKED: PyTorch missing\n", "")
        def check_output(cmd, **kw):
            if cmd[0] != "wsl.exe":
                return "False"
            if "--list" in cmd:
                return "stuck\nworking\n".encode("utf-16-le")
            if cmd[2] == "stuck":
                raise subprocess.TimeoutExpired(cmd, 30)
            return "/mnt/x\n"
        with tempfile.TemporaryDirectory() as tmp, mock.patch("builtins.print"), \
             mock.patch.multiple(qa, ROOT=Path(tmp), bounded=bounded, validate_sources=lambda: {"baseline": "test"},
                                 python_ok=lambda p: False), \
             mock.patch.object(qa.preflight, "gather", return_value=facts()), \
             mock.patch.object(qa.shutil, "which", return_value="wsl.exe"), \
             mock.patch.object(qa.subprocess, "check_output", check_output):
            out = Path(tmp) / "results"
            code = qa.orchestrate(out, quick=True)
            return code, json.loads((out / "summary.json").read_text()), json.loads((out / "preflight.json").read_text())

    def test_blocked_jobs_carry_reasons_and_one_stuck_distribution_does_not_hide_others(self):
        code, summary, flight = self.run_quick()
        self.assertEqual(code, 2)
        self.assertEqual(summary["counts"]["PASS"], 0)
        self.assertEqual(summary["blockedReasons"]["rocm-native-0"], "PyTorch missing")
        self.assertTrue(all(summary["blockedReasons"].values()))
        self.assertTrue(flight["certifiesNothing"])
        if os.name == "nt":
            self.assertIn("WSL_PATH_TIMEOUT", summary["blockedReasons"]["wsl-distro-0"])
            self.assertEqual(summary["blockedReasons"]["rocm-wsl-1"], "PyTorch missing")

class HostContractTests(unittest.TestCase):
    def test_u151_contract_pins_current_host_and_keeps_history(self):
        from host_playback_contract import load_contract, validate_sources
        current, history = load_contract(ENGINE / "host-playback-u151.json"), load_contract()
        self.assertEqual(current["revision"], "bc12af448c1e187dae786c6ce087c5499026aef8")
        self.assertEqual(history["revision"], "5c176ff7f9740de8bf2f7fa9b1e1ff42c7a7cbaa")
        self.assertEqual([x["path"] for x in current["files"]], [x["path"] for x in history["files"]])
        with self.assertRaisesRegex(ValueError, "digest"):
            validate_sources(current, {x["path"]: b"changed host" for x in current["files"]})


class ScopeTests(unittest.TestCase):
    def execute_scope(self,scope):
        calls=[]
        def bounded(cmd,cwd,log,timeout,cpu_only=False):
            calls.append((list(cmd),cpu_only))
            Path(log).write_text('ok')
            return subprocess.CompletedProcess(cmd,0,'ok','')
        with tempfile.TemporaryDirectory() as tmp, mock.patch('builtins.print'), \
             mock.patch.multiple(qa,ROOT=Path(tmp),bounded=bounded,validate_sources=lambda:{'baseline':'test'},
                                 python_ok=lambda p:True,candidates=lambda:[sys.executable],ffmpeg_paths=lambda:None), \
             mock.patch.object(qa.preflight,'gather',return_value=facts()), \
             mock.patch.dict(os.environ,{'OPSIS_CPU_ONLY':'0'}):
            out=Path(tmp)/'results'
            code=qa.orchestrate(out,scope=scope)
            return code,json.loads((out/'summary.json').read_text()),calls

    def test_cpu_excludes_every_hardware_worker(self):
        code,report,calls=self.execute_scope('cpu')
        self.assertEqual(code,0)
        self.assertEqual(report['executionScope'],'cpu')
        self.assertFalse(any('ai_worker.py' in ' '.join(cmd) for cmd,_ in calls))
        self.assertTrue(all(cpu for _,cpu in calls))
        names={j['name']:j for j in report['jobs']}
        for job in ('compute','vulkan','vulkan4k','amf','realesrgan','rife','sd','wan-inference','ltx-i2v','hummingbird-i2v'):
            self.assertEqual(names[job]['status'],'NOT_RUN')
        for job in ('plate-1920-30','plate-1920-60','plate-3840-30','plate-3840-60'):
            self.assertEqual(names[job]['status'],'PASS')

    def test_amd_skips_cpu_fixture_and_unit_replays(self):
        _,report,calls=self.execute_scope('amd')
        names={j['name']:j for j in report['jobs']}
        self.assertEqual(report['executionScope'],'amd')
        self.assertEqual(names['compute']['status'],'PASS')
        self.assertEqual(names['plate-3840-60']['status'],'NOT_RUN')
        self.assertFalse(any(' -m unittest ' in ' '+' '.join(cmd)+' ' for cmd,_ in calls))
        self.assertFalse(any(' plate-' in ' '.join(cmd) for cmd,_ in calls))

    def test_amd_never_overrides_cpu_only_guard(self):
        with mock.patch.dict(os.environ,{'OPSIS_CPU_ONLY':'1'}):
            with self.assertRaisesRegex(ValueError,'CPU-only'):qa.orchestrate(Path('unused'),scope='amd')

    def test_read_only_bundle_preflight_reports_absence(self):
        import bundle_preflight
        from workers import Blocked
        with mock.patch.object(bundle_preflight,'reviewed_bundle',side_effect=Blocked('not present')):
            doc=bundle_preflight.run()
        self.assertEqual([x['status'] for x in doc['jobs']],['BLOCKED']*4)
        self.assertFalse(doc['actualInference'])
        self.assertFalse(doc['physicalGPUCertified'])

if __name__ == "__main__":
    unittest.main()
