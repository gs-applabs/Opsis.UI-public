"""Fail closed on drift in the locally verified CPU dependency profile."""
import importlib.metadata as md
import json
import sys
from pathlib import Path

PROFILE = Path(__file__).with_name("requirements-modern-r101.txt")

def read_pins(path):
    pins = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.partition("#")[0].strip()
        if not line:
            continue
        name, sep, version = line.partition("==")
        if not sep or not name or not version or name in pins:
            raise ValueError(f"invalid or duplicate exact pin: {line}")
        pins[name] = version
    if not pins:
        raise ValueError("empty CPU profile")
    return pins

def verify(pins, version_lookup=md.version, python_version=None):
    if python_version is None:
        python_version = sys.version_info[:2]
    issues = []
    actual = {}
    if tuple(python_version) != (3, 15):
        issues.append("expected Python 3.15")
    for name, expected in pins.items():
        try:
            actual[name] = version_lookup(name)
        except md.PackageNotFoundError:
            actual[name] = None
        if actual[name] != expected:
            issues.append(f"{name}: expected {expected}, found {actual[name]}")
    return {"passed": not issues, "actual": actual, "issues": issues,
            "scope": "exact direct CPU pins; not transitive lock, GPU or AI certification"}

def main():
    report = verify(read_pins(PROFILE))
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
