"""Read-only AMD Vulkan inventory; no driver installation or fallback."""
import argparse
import importlib.metadata
import json
import platform
from pathlib import Path

def inventory(adapters):
    rows=[]
    for info in adapters:
        if str(info.get("backend_type","")).lower()!="vulkan":
            continue
        if str(info.get("adapter_type","")).lower() not in ("discretegpu","integratedgpu"):
            continue
        vendor=info.get("vendor_id")
        if type(vendor) is not int or vendor!=0x1002:
            continue
        device=info.get("device_id")
        rows.append({"vendorId":vendor,"deviceId":device if type(device) is int and device>0 else None,
                     "device":str(info.get("device","")),"driverDescription":str(info.get("description","")),
                     "adapterType":str(info.get("adapter_type",""))})
    return rows

def run():
    report={"schema":1,"os":platform.system(),"osRelease":platform.release(),
            "physicalGPUCertified":False,"status":"BLOCKED","adapters":[]}
    try:
        import wgpu
        report["wgpuVersion"]=importlib.metadata.version("wgpu")
        report["adapters"]=inventory([a.info for a in wgpu.gpu.enumerate_adapters_sync()])
        if not report["adapters"]:
            report["reason"]="No hardware Vulkan adapter with numeric AMD PCI vendor ID"
        else:
            report["status"]="INVENTORY_ONLY"
    except Exception as exc:
        report["reason"]=type(exc).__name__+": "+str(exc)[:500]
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--report",required=True,type=Path)
    a=p.parse_args()
    result=run()
    with a.report.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2)
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result["status"]=="INVENTORY_ONLY" else 1)
