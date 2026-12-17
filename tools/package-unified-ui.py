"""Assemble only verified public CI outputs. Never publish or replace consumer pins."""
import hashlib
import io
import json
import re
import sys
import runpy
import zipfile
from pathlib import Path
from ui_version import ROOT, version

def sha(data):
    return hashlib.sha256(data).hexdigest()

def one(root, filename):
    hits = list(root.rglob(filename))
    if len(hits) != 1 or not hits[0].is_file():
        raise ValueError(f"Expected one {filename} in {root}")
    return hits[0].read_bytes()

def checked_zip(root, filename, members):
    data = one(root, filename)
    check = one(root, filename + ".sha256").decode("ascii").split()
    if check != [sha(data), filename]:
        raise ValueError(f"Bad ZIP checksum: {filename}")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or set(names) != set(members):
            raise ValueError(f"Unexpected ZIP contents: {filename}")
        return {name: archive.read(name) for name in names}

def package(root, source, win_run, wpf_run, composition_run, license_path, dest):
    if not re.fullmatch(r"[a-f0-9]{40}", source):
        raise ValueError("Invalid source SHA")
    if not all(re.fullmatch(r"[1-9][0-9]*", r) for r in (win_run, wpf_run, composition_run)):
        raise ValueError("Invalid workflow run")
    root, dest = Path(root), Path(dest)
    product = version()
    wm = json.loads(one(root / "winforms", "manifest.json"))
    core = one(root / "winforms", "Opsis.UI.dll")
    if wm["source"] != source or str(wm["run"]) != win_run or wm["version"] != product or wm["assemblyVersion"] != "0.1.0.0" or wm["sha256"].lower() != sha(core):
        raise ValueError("Wrong WinForms artifact")
    c_names = ["Opsis.UI.dll", "Opsis.UI.Composition.dll", "Opsis.UI.Composition.Native.dll"]
    comp = checked_zip(root / "composition", f"Opsis.UI-{product}-composition-candidate.zip", c_names + ["LICENSE", "composition-manifest.json"])
    cm = json.loads(comp["composition-manifest.json"])
    if cm["source"] != source or cm["version"] != product or cm["nativeVersion"] != product or comp["Opsis.UI.dll"] != core:
        raise ValueError("Different canonical WinForms DLL in Composition")
    host = json.loads(one(root / "host", "provider-identity.json"))
    if host["source"] != source or host["hostVersion"] != "3.6.0.3800":
        raise ValueError("Wrong host evidence")
    for name in c_names:
        if sha(comp[name]) != cm["files"][name].lower() or sha(comp[name]) != host["files"][name].lower():
            raise ValueError(f"Different tested binary: {name}")
    wp = checked_zip(root / "wpf", f"Opsis.UI.Wpf-{product}-net11-reproducible.zip", ["LICENSE", "Opsis.UI.Wpf.dll", "Opsis.UI.Wpf.dll.sha256", "manifest.json"])
    pm = json.loads(wp["manifest.json"])
    if pm["source"] != source or pm["version"] != product or pm["fileVersion"] != product+".0" or pm["assemblyVersion"] != "0.6.1.0" or pm["assemblyName"] != "Opsis.UI.Wpf" or pm["targetFramework"] != "net11.0-windows" or pm["sha256"].lower() != sha(wp["Opsis.UI.Wpf.dll"]):
        raise ValueError("Wrong WPF artifact")
    if wp["Opsis.UI.Wpf.dll.sha256"].decode("ascii").split() != [sha(wp["Opsis.UI.Wpf.dll"]), "Opsis.UI.Wpf.dll"]:
        raise ValueError("Wrong WPF DLL checksum")
    license_bytes = Path(license_path).read_bytes()
    if comp["LICENSE"] != license_bytes or wp["LICENSE"] != license_bytes:
        raise ValueError("License mismatch")
    files = {name: comp[name] for name in c_names}
    files["Opsis.UI.Wpf.dll"] = wp["Opsis.UI.Wpf.dll"]
    files["LICENSE"] = license_bytes
    # Include the exact generated design adapters, not a second hand-maintained CSS copy.
    exports = runpy.run_path(str(ROOT / "tools/export-ui6-tokens.py"))["outputs"]()
    for path, content in exports.items():
        data = path.read_bytes()
        if data != content.encode("utf-8"):
            raise ValueError(f"Stale design export: {path}")
        files[path.relative_to(ROOT).as_posix()] = data
    manifest = dict(schema=1, source=source, version=product, wpfVersion=product,
                    wpfAssemblyVersion=pm["assemblyVersion"], wpfAssemblyName=pm["assemblyName"],
                    wpfFileVersion=pm["fileVersion"], wpfTargetFramework=pm["targetFramework"],
                    designVersion=product,
                    runs=dict(winforms=win_run, wpf=wpf_run, composition=composition_run),
                    hostSource=host["hostSource"], files={name:sha(data) for name,data in files.items()},
                    status="development-candidate-not-release", physicalAcceptance="NOT_TESTED")
    files["manifest.json"] = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / f"Opsis.UI-unified-{product}-development.zip"
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_STORED) as out:
        for name, value in sorted(files.items()):
            info = zipfile.ZipInfo(name, date_time=(1980,1,1,0,0,0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            out.writestr(info, value)
    with zipfile.ZipFile(target) as check:
        if check.namelist() != sorted(files) or any(check.read(name) != value for name,value in files.items()):
            raise ValueError("Unified package readback failed")
    (dest / (target.name + ".sha256")).write_text(sha(target.read_bytes()) + "  " + target.name + "\n", encoding="ascii")
    (dest / "manifest.json").write_bytes(files["manifest.json"])

if __name__ == "__main__":
    package(*sys.argv[1:])
