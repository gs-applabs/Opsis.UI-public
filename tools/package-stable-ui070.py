"""Package the owner-authorized stable core release from exact tested bytes."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile
import xml.etree.ElementTree as ET

SOURCE = "d96d01df75d681255cb981ecb022971816c794ea"
BASE = "78baa56b34b8cc59a5ac1a4cb91dcda502a9bbb9"
CENTRAL = "f484e155d5df0fce530b80121af4ae894bcca01b"
RUN = "52057591603"
ARTIFACT = "17954818340"
ARTIFACT_HASH = "e2138532af739e3f6586940051cd0d4db5dc224f4a4772bb60922a393d8a103c"
ORIGINAL_HASH = "e4a02b1190cc6cb0435279ea4a4ebae520a7160280647ec65354be7594b0eee3"
CORE = {
    "Opsis.UI.dll": "1a0abf38ad63c0a3f3bf21ad08ef781cad621320c6d2e2669082027ee36a86f9",
    "Opsis.UI.Wpf.dll": "2361d9aa10c08faa7d6854e59b11920e846f85728e69803839940984b201fa51",
}
RECEIPTS = {
    "Chronikologio-WPF": ("0477c9efc3f50e73966f715d2289bfb5cbbac97e", None),
    "ENFIA": ("11d99faecb1e6a34ad2d1679f9b47763750e780a", 1027),
    "GearWin": ("dcc96a4c6b082c15ab6b1012c7e8203beb7ad2f0", 3259),
    "HELLENIKA": ("41ad752abbc098401b0d852a58485d80f11d93f7", 131),
    "Kombos": ("fb74fb7b31f8360286e3f311b454d015e1e198c8", 285),
    "PGK": ("77c41bdddd063336614c5f89eba3442ca985c346", None),
}
COMPOSITION = {
    "Opsis.UI.Composition.dll": "a433aeb596de0e9dbed3b345d3e1cab77b719c5dceb2e71e980d13031e16fea8",
    "Opsis.UI.Composition.Native.dll": "d0c0bbd41bc25af510a6fd8288bba8074182c9411bfa776e6be60038c0a9394f",
}
def require(ok, msg):
    if not ok:
        raise ValueError(msg)
def sha(b):
    return hashlib.sha256(b).hexdigest()
def decode(b):
    return json.loads(b.decode("utf-8-sig"))
def read(z, name):
    hits = [i for i in z.infolist() if i.filename == name]
    require(len(hits) == 1 and not hits[0].is_dir() and hits[0].file_size < 32*1024*1024, "Missing, duplicate or oversized member: "+name)
    return z.read(hits[0])
def jsonbytes(obj):
    return (json.dumps(obj, indent=2, sort_keys=True)+"\n").encode()
def package(out, name, files, manifest):
    path = out / name
    require(not path.exists(), "Refusing overwrite: "+name)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for key, data in sorted({**files, "manifest.json": jsonbytes(manifest)}.items()):
            info = zipfile.ZipInfo(key, (2026,12,27,0,0,0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            z.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(path) as z:
        require(z.testzip() is None, "Package CRC")
        for key, data in files.items():
            require(read(z,key)==data, "Packaged bytes differ: "+key)
    (out/(name+".sha256")).write_text(sha(path.read_bytes())+"  "+name+"\n",encoding="ascii")
    print("Verified package", name, sha(path.read_bytes()))

def main():
    evidence, original, out = map(Path, sys.argv[1:])
    require(sha(evidence.read_bytes()) == ARTIFACT_HASH, "Exact CI artifact SHA256")
    require(sha(original.read_bytes()) == ORIGINAL_HASH, "Original unified ZIP SHA256")
    with zipfile.ZipFile(evidence) as e, zipfile.ZipFile(original) as b:
        m = decode(read(e,"provider-evidence/manifest.json"))
        require(m["source"]==SOURCE and m["baseSource"]==BASE and str(m["run"])==RUN and m["version"]=="0.7.0", "Provider receipt source/run/version")
        require(m["status"]=="tested-development-candidate" and m["winformsTests"]==284 and m["notificationTests"]==8, "Provider test receipt")
        require({k:v.lower() for k,v in m["files"].items()}==CORE,"Provider manifest hashes")
        trx=ET.fromstring(read(e,"provider-evidence/ui.trx"))
        counters=trx.find(".//{*}Counters")
        require(counters is not None and counters.get("passed")=="284" and counters.get("total")=="284" and counters.get("failed")=="0","Provider TRX")
        smoke=read(e,"provider-evidence/wpf-smoke.txt").decode("utf-8-sig")
        markers=["Shared notification routing: PASS","Scope isolation and repair: PASS","Extended native controls: PASS","Selection templates and list state: PASS","Density resources and automation inspection: PASS","Toggle alignment and access keys: PASS","Visual audit: 45 render captures and contrast/automation PASS","Resource churn: PASS"]
        require(all(marker in smoke for marker in markers),"WPF smoke")
        require(len([n for n in e.namelist() if n.startswith("provider-evidence/visual/") and n.endswith(".png")])==45,"WPF capture count")
        for app,(source,count) in RECEIPTS.items():
            r=decode(read(e,"serial-results/"+app+"/receipt.json"))
            require(r["source"]==source and r["provider"]==SOURCE and r["sha256"].lower()==CORE["Opsis.UI.Wpf.dll"] and r["status"]=="PASS" and r["deployedCopies"]==1, "Consumer receipt "+app)
            if count is not None: require(r["testsPassed"]==count,"Consumer count "+app)
        live=decode(read(e,"compat-results/loaded-ui.json"))
        gate=decode(read(e,"compat-results/runtime-gate.json"))
        require(live["sha256"].lower()==CORE["Opsis.UI.dll"] and live["loadedAssemblyCount"]==1 and live["isDefaultLoadContext"] is True,"Host runtime")
        require(gate["candidateSource"]==SOURCE and gate["uiSha256"].lower()==CORE["Opsis.UI.dll"],"Host source receipt")
        for name,count in (("crawler",117),("chronikologio",95)):
            ctr=ET.fromstring(read(e,"compat-results/"+name+".trx")).find(".//{*}Counters")
            require(ctr is not None and ctr.get("passed")==str(count) and ctr.get("total")==str(count) and ctr.get("failed")=="0","Plugin tests "+name)
        base=decode(read(b,"manifest.json"))
        require(base==decode(read(e,"provider-evidence/original-base-manifest.json")) and base["source"]==BASE,"Original distribution identity")
        files={k:read(e,"provider-evidence/"+k) for k in CORE}
        for k,v in CORE.items(): require(sha(files[k])==v,"Core bytes "+k)
        for k,v in base["files"].items():
            if k=="LICENSE" or k.startswith("design/"):
                files[k]=read(b,k)
                require(sha(files[k])==v,"Design/license bytes "+k)
        require(files["LICENSE"]==read(e,"provider-evidence/LICENSE"),"License mismatch")
        composition={k:read(b,k) for k in COMPOSITION}
        for k,v in COMPOSITION.items(): require(sha(composition[k])==v,"Composition bytes "+k)
        composition["LICENSE"]=files["LICENSE"]
        notes=Path("distribution/0.7.0/README.md").read_bytes()
        files["README.md"]=notes
        manifest={"schema":1,"version":"0.7.0","status":"stable-core-library","source":SOURCE,"centralCommit":CENTRAL,"acceptanceRun":RUN,"acceptanceArtifact":ARTIFACT,"acceptanceArtifactSha256":ARTIFACT_HASH,"baseSource":BASE,"targetFramework":"net11.0-windows","winformsAbi":"0.1.0.0","wpfAbi":"0.6.1.0","fileVersion":"0.7.0.0","tests":{"winforms":284,"notificationsIncluded":8,"wpfSmokeMarkers":8,"wpfRenderCaptures":45},"consumerReceipts":{k:v[0] for k,v in RECEIPTS.items()},"mediaSuiteRenderer":"NOT_TESTED_RUNTIME_VERSION_GATE_FAILED","physicalApplicationAcceptance":"NOT_TESTED","productionConsumerPins":"UNCHANGED","files":{k:sha(v) for k,v in files.items()}}
        out.mkdir(parents=True,exist_ok=False)
        package(out,"Opsis.UI-0.7.0-net11.zip",files,manifest)
        (out/"manifest.json").write_bytes(jsonbytes(manifest))
        optional={"schema":1,"version":"0.7.0","status":"optional-composition-separate-evidence","source":BASE,"originalRun":base["runs"]["composition"],"physicalAcceptance":"NOT_TESTED","files":{k:sha(v) for k,v in composition.items()}}
        package(out,"Opsis.UI.Composition-0.7.0-optional.zip",composition,optional)
        (out/"composition-manifest.json").write_bytes(jsonbytes(optional))
        print("PASS exact stable core payload and separate optional Composition")

if __name__=="__main__":
    main()
