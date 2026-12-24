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
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def files(folder):
    return {p.relative_to(folder).as_posix(): digest(p) for p in sorted(folder.rglob("*")) if p.is_file()}


def create(folder):
    found = files(folder)
    if not found:
        raise SystemExit(f"{folder} has no files")
    manifest_file = folder / "manifest.json"
    manifest = json.loads(manifest_file.read_text(encoding="utf-8")) if manifest_file.is_file() else {}
    listed = manifest.get("files")
    if isinstance(listed, dict):
        wrong = sorted(n for n, h in listed.items() if n in found and found[n] != h)
        if wrong:
            raise SystemExit("manifest.json disagrees with the files: " + ", ".join(wrong))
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
    expected = {c["name"]: c["hashes"][0]["content"] for c in sbom["components"]}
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
