"""Read-only QA preflight: what is certainly blocked, and why, before any heavy or networked step.

No installation, download, model import, GPU enumeration or WSL start. PRECONDITIONS_MET is not a pass:
adapter, driver, VRAM and runtime behaviour are only established by the physical workers.
"""
import argparse, json, os, shutil, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent
ROOT = ENGINE.parents[1]
for p in (str(HERE), str(ENGINE)):
    if p not in sys.path:
        sys.path.insert(0, p)
from qa_policy import wan_host_reasons, fixture_reasons
from resource_guard import available_ram

CORE = ("numpy", "cv2", "scipy", "PIL", "wgpu", "trimesh")
AI = ("torch",)
PROBE = ("import sys,struct,json,importlib.util as u;print(json.dumps(dict(version=list(sys.version_info[:3]),"
         "bits=struct.calcsize('P')*8,modules={n:u.find_spec(n) is not None for n in %r})))" % (CORE + AI,))

def probe_interpreter(path):
    """find_spec only: nothing (in particular not PyTorch) is imported."""
    try:
        r = subprocess.run([str(path), "-B", "-c", PROBE], capture_output=True, text=True, timeout=60)
        if r.returncode:
            return {"path": str(path), "error": f"exit {r.returncode}"}
        return dict(json.loads(r.stdout.strip().splitlines()[-1]), path=str(path))
    except subprocess.TimeoutExpired:
        return {"path": str(path), "error": "probe timed out after 60 s"}
    except (OSError, ValueError, IndexError) as e:
        return {"path": str(path), "error": type(e).__name__}

def ffmpeg_facts():
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    facts = {"ffmpeg": bool(ffmpeg), "ffprobe": bool(ffprobe), "vp9": False, "av1_amf": False}
    if ffmpeg:
        try:
            text = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=30).stdout
            facts.update(vp9="libvpx-vp9" in text, av1_amf="av1_amf" in text)
        except (OSError, subprocess.TimeoutExpired):
            facts["error"] = "encoder listing failed"
    return facts

def bundle_present(kind, places):
    return any((p / (kind + ".json")).is_file() and (p / (kind + ".trusted.sha256")).is_file() and (p / kind).is_dir() for p in places)

def gather(pythons, root=ROOT):
    places = [root / "QA-MODELS"]
    downloads = Path.home() / "Downloads"
    if downloads.is_dir():
        places += [p / "QA-MODELS" for p in downloads.glob("OPSIS*") if p.is_dir()]
    try:
        disk = shutil.disk_usage(root).free
    except OSError:
        disk = None
    return {
        "availableRAMBytes": available_ram(), "freeDiskBytes": disk,
        "interpreters": [probe_interpreter(p) for p in pythons],
        "ffmpeg": ffmpeg_facts(),
        "wslExecutable": os.name == "nt" and shutil.which("wsl.exe") is not None,
        "wanSnapshotPresent": False,
        "bundles": {k: bundle_present(k, places) for k in ("ltx", "realesrgan", "rife", "sd")},
    }

def evaluate(facts):
    interpreters = [i for i in facts["interpreters"] if "error" not in i]
    core = any(i["bits"] == 64 and all(i["modules"].get(n) for n in CORE) for i in interpreters)
    torch = any(i["modules"].get("torch") for i in interpreters)
    ff = facts["ffmpeg"]
    jobs = {}
    def job(name, reasons, needs):
        reasons = [x for x in reasons if x]
        jobs[name] = {"status": "BLOCKED" if reasons else "PRECONDITIONS_MET", "reasons": reasons, "stillUnverified": needs}
    no_core = None if core else "NO_CORE_INTERPRETER: no probed 64-bit interpreter has " + ", ".join(CORE)
    media = None if ff["ffmpeg"] and ff["ffprobe"] else "MISSING_FFMPEG: ffmpeg and ffprobe are required"
    vp9 = None if ff.get("vp9") else "MISSING_ENCODER: libvpx-vp9 not listed by ffmpeg"
    for name in ("compute", "vulkan", "vulkan4k"):
        job(name, [no_core], "unique RX 7900 GRE Vulkan adapter")
    job("amf", [no_core, media, None if ff.get("av1_amf") else "MISSING_ENCODER: av1_amf not listed by ffmpeg"], "physical AMF encode; adapter not pinned")
    for width, seconds in ((1920, 30), (1920, 60), (3840, 30), (3840, 60)):
        job(f"plate-{width}-{seconds}", [no_core, media, vp9] + fixture_reasons(width, facts["availableRAMBytes"], facts["freeDiskBytes"]), "full render and decode")
    for kind in ("realesrgan", "rife", "sd"):
        job(kind, [no_core, None if facts["bundles"][kind] else f"NO_REVIEWED_BUNDLE: QA-MODELS/{kind} with manifest and trusted hash"], "adapter mapping and actual inference")
    runtime = None
    if not torch and not facts["wslExecutable"]:
        runtime = "NO_ROCM_RUNTIME: no probed interpreter has torch and wsl.exe is absent"
    unverified = "ROCm GPU operation" if torch else "WSL distribution, /dev/dxg, rocminfo target and ROCm wheels"
    wan = [runtime] + wan_host_reasons(facts["availableRAMBytes"], facts["freeDiskBytes"], facts["wanSnapshotPresent"])
    job("wan-inference", wan, unverified + "; free VRAM and BF16. A WSL guest sees only its own memory allotment, usually less than the host")
    job("ltx-i2v", [runtime, None if facts["bundles"]["ltx"] else "NO_REVIEWED_BUNDLE: QA-MODELS/ltx with manifest and trusted hash"], unverified)
    job("hummingbird-i2v", ["NO_REVIEWED_BUNDLE: no reviewed Hummingbird runtime/checkpoint adapter exists in this source"], "not implemented")
    return {"schema": 1, "jobs": jobs, "blocked": sum(j["status"] == "BLOCKED" for j in jobs.values()),
            "approved": False, "certifiesNothing": True}

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--python", action="append", help="interpreter to probe; default is this one")
    p.add_argument("--report", type=Path)
    a = p.parse_args()
    facts = gather(a.python or [sys.executable])
    doc = dict(evaluate(facts), facts=facts)
    text = json.dumps(doc, indent=2).replace(json.dumps(str(Path.home()))[1:-1], "<USER_HOME>")
    if a.report:
        with a.report.open("x", encoding="utf-8") as f:
            f.write(text + "\n")
    print(text)
    sys.exit(0)
