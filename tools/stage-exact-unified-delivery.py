"""Preserve only the two immutable, hash-locked CI packages on the public delivery ref."""
import hashlib
import io
import json
from pathlib import Path
import sys
import zipfile

SOURCE = "86e34e326175d818b8e9de756c2bc2a84fe741b6"
UNIFIED = "Opsis.UI-unified-0.7.0-development.zip"
WPF = "Opsis.UI.Wpf-0.6.1-net11.zip"
UH = "c695a8737d1aaa94bfb968112718848b8f9b5566b803d2eb10de133529381abe"
WH = "0f8445a9d2038a1624bea73cf06ec4ed3649fb0537621efb5acb58d5de8fb271"
HASHES = {
    "LICENSE": "ac3d82b164fe4b08735edfe1f541abf24b94233877b0ba99b7545f3209457a67",
    "Opsis.UI.dll": "84fa9cb89627af87c28f467403c48f24ec43db8c8d0aca319652470b4f914737",
    "Opsis.UI.Wpf.dll": "7dba792bc8721780ef1f405ce485a4e7798d7ae316d3dfbfe58b5049a9c086ab",
    "Opsis.UI.Composition.dll": "859e6201720ad479ab3278b6b4f1ebe1176bb9270010ca44354438de8dd9397f",
    "Opsis.UI.Composition.Native.dll": "e4d5af301a62ac679e6f95f1e7ea2999ce9bbe2ee76489450541e04bc4fb5885",
}

def check(ok, msg):
    if not ok:
        raise ValueError(msg)

def digest(b):
    return hashlib.sha256(b).hexdigest()

def one(root, name):
    hits = list(root.rglob(name))
    check(len(hits) == 1 and hits[0].is_file(), "Missing or ambiguous: " + name)
    check(hits[0].stat().st_size < 32 * 1024 * 1024, "Oversized input")
    return hits[0].read_bytes()

def members(b, names):
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        check(len(z.infolist()) == len(names) and set(z.namelist()) == set(names), "ZIP members")
        check(all(not x.is_dir() and x.file_size < 16 * 1024 * 1024 for x in z.infolist()), "ZIP bounds")
        return {name: z.read(name) for name in names}

def main():
    u, w = map(Path, sys.argv[1:])
    ub, wb = one(u, UNIFIED), one(w, WPF)
    check(digest(ub) == UH and digest(wb) == WH, "Exact ZIP hashes")
    check(one(u, UNIFIED + ".sha256").decode("ascii").split() == [UH, UNIFIED], "Unified sidecar")
    check(one(w, WPF + ".sha256").decode("ascii").split() == [WH, WPF], "WPF sidecar")
    up = members(ub, set(HASHES) | {"manifest.json"})
    wp = members(wb, {"LICENSE", "manifest.json", "Opsis.UI.Wpf.dll", "Opsis.UI.Wpf.dll.sha256", "resource-audit.json", "smoke.txt"})
    expected = dict(schema=1, source=SOURCE, version="0.7.0", wpfVersion="0.6.1", runs={"winforms":"49213215998","wpf":"49213215909","composition":"49213215915"}, hostSource="2e349a04c93c082ce67e3b0f7b07e3706d2b73a2", status="development-candidate-not-release", physicalAcceptance="NOT_TESTED", files=HASHES)
    check(json.loads(up["manifest.json"]) == expected, "Unified manifest")
    check(up["manifest.json"] == one(u, "manifest.json"), "Outer unified manifest")
    check(wp["manifest.json"] == one(w, "manifest.json"), "Outer WPF manifest")
    wm = json.loads(wp["manifest.json"].decode("utf-8-sig"))
    check(wm["source"] == SOURCE and str(wm["run"]) == "49213215909" and wm["sha256"] == HASHES["Opsis.UI.Wpf.dll"] and wm["assemblyVersion"] == "0.6.1.0", "WPF identity")
    for k, v in HASHES.items():
        check(digest(up[k]) == v, k)
    check(wp["Opsis.UI.Wpf.dll"] == up["Opsis.UI.Wpf.dll"] and wp["LICENSE"] == up["LICENSE"], "WPF equality")
    out = Path("delivery/unified-0.7.0-exact")
    files = {**up, UNIFIED:ub, WPF:wb, "WPF-manifest.json":wp["manifest.json"]}
    files["README.md"] = ("# Exact public development candidate\n\nSource: " + SOURCE + "\n\nNot a stable release. Physical acceptance pending. Original CI packages preserved without rebuilding.\n").encode()
    out.mkdir(parents=True, exist_ok=True)
    check(not out.is_symlink() and all(not p.is_symlink() for p in out.iterdir()), "Unsafe delivery directory")
    check(set(p.name for p in out.iterdir()).issubset(files), "Unexpected delivery files")
    for k, b in files.items():
        p = out / k
        if p.exists():
            check(p.read_bytes() == b, "Existing delivery differs: " + k)
        else:
            p.write_bytes(b)
    print("PASS: exact public development candidate, two ZIPs and all binary payloads")

if __name__ == "__main__":
    main()
