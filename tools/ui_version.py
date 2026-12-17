"""Canonical product version; independent assembly ABI identities."""
from pathlib import Path
import re
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
ABIS = {"Opsis.UI": "0.1.0.0", "Opsis.UI.Composition": "0.1.0.0", "Opsis.UI.Wpf": "0.6.1.0"}

def version(root=ROOT):
    root = Path(root)
    nodes = ET.parse(root / "Directory.Build.props").findall("./PropertyGroup/OpsisUiVersion")
    if len(nodes) != 1 or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", nodes[0].text or ""):
        raise ValueError("Invalid common product version")
    for name, abi in ABIS.items():
        doc = ET.parse(root / "src" / name / (name + ".csproj"))
        for key, expected in {"Version":"$(OpsisUiVersion)", "FileVersion":"$(OpsisUiVersion).0", "AssemblyVersion":abi}.items():
            values = doc.findall("./PropertyGroup/" + key)
            if len(values) != 1 or values[0].text != expected:
                raise ValueError(f"{name}: wrong {key}; expected {expected}")
    return nodes[0].text
