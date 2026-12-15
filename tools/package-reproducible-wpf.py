"""Deterministic WPF distribution (no timestamps or volatile runtime reports)."""
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path
from ui_version import version

def package(dll_path, license_path, source, sdk, destination):
    if not re.fullmatch(r"[a-f0-9]{40}", source):
        raise ValueError("Expected exact source SHA")
    dll = Path(dll_path).read_bytes()
    if not dll.startswith(b"MZ"):
        raise ValueError("Expected Windows assembly")
    sha = hashlib.sha256(dll).hexdigest()
    manifest = dict(schema=1, source=source, sdk=sdk, version=version(), fileVersion=version()+".0",
                    targetFramework="net11.0-windows", assemblyName="Opsis.UI.Wpf",
                    assemblyVersion="0.6.1.0", sha256=sha,
                    status="development-candidate-not-release")
    files = {
        "LICENSE": Path(license_path).read_bytes(),
        "Opsis.UI.Wpf.dll": dll,
        "Opsis.UI.Wpf.dll.sha256": (sha + "  Opsis.UI.Wpf.dll\n").encode("ascii"),
        "manifest.json": (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode("utf-8"),
    }
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_STORED) as out:
        for name, value in sorted(files.items()):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            out.writestr(info, value)
    with zipfile.ZipFile(destination) as check:
        if check.namelist() != sorted(files) or any(check.read(name) != value for name,value in files.items()):
            raise ValueError("Package readback failed")

if __name__ == "__main__":
    package(*sys.argv[1:])
