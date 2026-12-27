#!/usr/bin/env python3
"""R5 CORE-06: SBOM, provenance and tamper check for a staged delivery folder.

  python tools/sbom.py create delivery/<folder>   writes delivery/<folder>.sbom.json
  python tools/sbom.py verify delivery/<folder>   fails on any added, removed or changed file

The SBOM is CycloneDX 1.5. It is NOT signed: signing needs keys the project does not have, so it
detects accidents and tampering with the files only while the SBOM itself comes from a trusted place (Git).
"""
import hashlib
import json
import sys
import re
import zipfile
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def files(folder):
    found = {}
    for p in sorted(folder.rglob("*")):
        if p.is_symlink():
            raise SystemExit("Unsafe symbolic link: " + p.relative_to(folder).as_posix())
        if p.is_file():
            found[p.relative_to(folder).as_posix()] = digest(p)
    return found


def validate_manifest(folder, manifest, found):
    listed = manifest.get("files")
    if listed is None:
        return
    if not isinstance(listed, dict) or not all(
        isinstance(n, str) and n and not n.startswith("/") and "\\" not in n and ":" not in n
        and all(part not in ("", ".", "..") for part in n.split("/"))
        and isinstance(h, str) and re.fullmatch(r"[a-fA-F0-9]{64}", h)
        for n, h in listed.items()
    ):
        raise SystemExit("Invalid manifest file inventory")
    wrong = sorted(n for n, h in listed.items() if n in found and found[n] != h.lower())
    if wrong:
        raise SystemExit("manifest.json disagrees with the files: " + ", ".join(wrong))
    missing = set(listed) - found.keys()
    if not missing:
        return
    # The existing exact delivery keeps design files inside the immutable
    # unified ZIP, not as loose copies. Check those bytes instead of silently
    # exempting missing manifest entries. Never extract the archive.
    version = manifest.get("version")
    if not isinstance(version, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise SystemExit("Missing manifest files: " + ", ".join(sorted(missing)))
    name = f"Opsis.UI-unified-{version}-development.zip"
    if name not in found:
        raise SystemExit("Missing manifest files: " + ", ".join(sorted(missing)))
    try:
        with zipfile.ZipFile(folder / name) as archive:
            members = archive.infolist()
            names = [entry.filename for entry in members]
            if (len(names) != len(set(names)) or set(names) != set(listed) | {"manifest.json"}
                or any(entry.is_dir() or entry.file_size > 32 * 1024 * 1024 for entry in members)
                or sum(entry.file_size for entry in members) > 128 * 1024 * 1024):
                raise SystemExit("Invalid unified ZIP inventory")
            if archive.read("manifest.json") != (folder / "manifest.json").read_bytes():
                raise SystemExit("Unified ZIP manifest differs")
            for path, expected in listed.items():
                if hashlib.sha256(archive.read(path)).hexdigest() != expected.lower():
                    raise SystemExit("Unified ZIP member differs: " + path)
    except (OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError) as exc:
        raise SystemExit("Invalid unified ZIP: " + str(exc)) from exc


def create(folder):
    found = files(folder)
    if not found:
        raise SystemExit(f"{folder} has no files")
    manifest_file = folder / "manifest.json"
    manifest = json.loads(manifest_file.read_text(encoding="utf-8")) if manifest_file.is_file() else {}
    validate_manifest(folder, manifest, found)
    version = manifest.get("designVersion") or manifest.get("version") or "unknown"
    properties = [{"name": "opsis:signature", "value": "none"}]
    for key in ("source", "hostSource", "status", "physicalAcceptance"):
        if manifest.get(key):
            properties.append({"name": "opsis:" + key, "value": str(manifest[key])})
    for workflow, run in sorted(manifest.get("runs", {}).items()):
        properties.append({"name": "opsis:run:" + workflow, "value": str(run)})
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "metadata": {
            "component": {"type": "library", "name": "Opsis.UI", "version": version,
                          "licenses": [{"license": {"id": "MIT"}}]},
            "properties": properties,
        },
        "components": [{"type": "file", "name": name, "hashes": [{"alg": "SHA-256", "content": value}]}
                       for name, value in found.items()],
    }


def verify(folder, sbom):
    expected = {}
    for component in sbom["components"]:
        name = component["name"]
        hashes = component["hashes"]
        if (name in expected or len(hashes) != 1 or hashes[0]["alg"] != "SHA-256"
            or not re.fullmatch(r"[a-fA-F0-9]{64}", hashes[0]["content"])):
            raise SystemExit("Invalid or duplicate SBOM component: " + name)
        expected[name] = hashes[0]["content"].lower()
    found = files(folder)
    problems = [f"missing: {n}" for n in sorted(expected.keys() - found.keys())]
    problems += [f"unexpected: {n}" for n in sorted(found.keys() - expected.keys())]
    problems += [f"changed: {n}" for n in sorted(expected.keys() & found.keys()) if expected[n] != found[n]]
    return problems


def main(argv):
    if len(argv) != 2 or argv[0] not in ("create", "verify"):
        raise SystemExit(__doc__)
    folder = Path(argv[1]).resolve()
    if not folder.is_dir():
        raise SystemExit(f"not a folder: {folder}")
    target = folder.with_name(folder.name + ".sbom.json")
    if argv[0] == "create":
        target.write_text(json.dumps(create(folder), indent=2) + "\n", encoding="utf-8", newline="\n")
        print(target.name)
        return
    problems = verify(folder, json.loads(target.read_text(encoding="utf-8")))
    if problems:
        raise SystemExit("\n".join(problems))
    print("OK")


if __name__ == "__main__":
    main(sys.argv[1:])
