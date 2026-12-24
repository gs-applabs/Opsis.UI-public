"""Preserve only the two immutable, hash-locked CI packages on the public delivery ref."""
import hashlib
import io
import json
from pathlib import Path
import sys
import zipfile

SOURCE = "78baa56b34b8cc59a5ac1a4cb91dcda502a9bbb9"
UNIFIED = "Opsis.UI-unified-0.7.0-development.zip"
WPF = "Opsis.UI.Wpf-0.7.0-net11-reproducible.zip"
UH = "e4a02b1190cc6cb0435279ea4a4ebae520a7160280647ec65354be7594b0eee3"
WH = "db07e7c5481c00b3b4c9c0656474017b96bf7a7bb6b59cbdcf06a2f6a00f3a96"
HASHES = {
    "LICENSE": "ac3d82b164fe4b08735edfe1f541abf24b94233877b0ba99b7545f3209457a67",
    "Opsis.UI.dll": "5247e328b82b742d393e59cdc730d8a5fee4a447b114acf31beea943172ce71d",
    "Opsis.UI.Wpf.dll": "6c0c00e6119b7c95fe39920bfaff0a3568b4535b5cbfdbfc22ffc0cd8a165a75",
    "Opsis.UI.Composition.dll": "a433aeb596de0e9dbed3b345d3e1cab77b719c5dceb2e71e980d13031e16fea8",
    "Opsis.UI.Composition.Native.dll": "d0c0bbd41bc25af510a6fd8288bba8074182c9411bfa776e6be60038c0a9394f",
}

# Design exports travel inside the unified ZIP only; the repository already holds their sources under design/.
DESIGN = {
    "design/opsis-ui6-manifest.json": "ff73b7bea8fb252bc168f894bdfb2e3691342e854731034ff59419c89fb73fc5",
    "design/opsis-ui6-tokens.json": "677f8492eb57f5e4d3dcaae982ccc3af9ec210bbb31a0c2d913d24a148e42dbf",
    "design/opsis-ui6.css": "1a7b018b755b97a540d8835b1a1e2d969e914968631ab5cdaa0b576a57126b30",
    "design/wpf/opsis-ui6-contrast.xaml": "8eafe98ae664e64fc46ab66af2fc0968b0bc795b851279be1be5a3ae0464df70",
    "design/wpf/opsis-ui6-dark.xaml": "d9689fefe7479c0fb9f21d240baab8046ebfb7283ea68682c5c545fa4c2029eb",
    "design/wpf/opsis-ui6-dawn.xaml": "c84ee4dcefe56109325deb4db4bb6e72f4889a3b23269d2ca61cf5416bdc0f8b",
    "design/wpf/opsis-ui6-forest.xaml": "fe844a6d3dc70a80b783498a7b4951682fd153d35311a09b588f6f75fdaebf95",
    "design/wpf/opsis-ui6-light.xaml": "ae9af5445fd5efb32706e963ba91ac72667e6e77135ab9752384f3a36483d6b8",
    "design/wpf/opsis-ui6-midnight.xaml": "c4e49272d95babb39351052196ec59a2c62a4b4774025ee9b5fdfb3a3ab26fc2",
    "design/wpf/opsis-ui6-signatureglass.xaml": "66c1c23a0e3fbe64d6986e4b381018f22376330af601105334142c30d9a8ec9f",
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
    up = members(ub, set(HASHES) | set(DESIGN) | {"manifest.json"})
    wp = members(wb, {"LICENSE", "manifest.json", "Opsis.UI.Wpf.dll", "Opsis.UI.Wpf.dll.sha256"})
    expected = dict(schema=1, source=SOURCE, version="0.7.0", designVersion="0.7.0", wpfVersion="0.7.0", wpfAssemblyName="Opsis.UI.Wpf", wpfAssemblyVersion="0.6.1.0", wpfFileVersion="0.7.0.0", wpfTargetFramework="net11.0-windows", runs={"winforms":"51488646691","wpf":"51488646688","composition":"51488646978"}, hostSource="c0bd25e0b6cf7e4474b76fab7b86e961d87db363", status="development-candidate-not-release", physicalAcceptance="NOT_TESTED", files={**HASHES, **DESIGN})
    check(json.loads(up["manifest.json"]) == expected, "Unified manifest")
    check(up["manifest.json"] == one(u, "manifest.json"), "Outer unified manifest")
    wm = json.loads(wp["manifest.json"].decode("utf-8-sig"))
    check(wm["source"] == SOURCE and wm["sha256"] == HASHES["Opsis.UI.Wpf.dll"] and wm["assemblyVersion"] == "0.6.1.0", "WPF identity")
    for k, v in {**HASHES, **DESIGN}.items():
        check(digest(up[k]) == v, k)
    check(wp["Opsis.UI.Wpf.dll"] == up["Opsis.UI.Wpf.dll"] and wp["LICENSE"] == up["LICENSE"], "WPF equality")
    out = Path("delivery/unified-0.7.0-exact")
    files = {**{k: up[k] for k in [*HASHES, "manifest.json"]}, UNIFIED:ub, WPF:wb, "WPF-manifest.json":wp["manifest.json"]}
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
