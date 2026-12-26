"""Render-time source inventory from the exact validated editable scene.
Review metadata only, never automatic release approval.
"""
CC0="https://creativecommons.org/publicdomain/zero/1.0/"
def sources(doc):
    records={}
    for i,o in enumerate(doc["objects"]):
        for slot,m in o.get("pbr",{}).get("textures",{}).items():
            key=(m["source"],m["sha256"])
            if key not in records:
                records[key]={"kind":"texture","source":m["source"],"sha256":m["sha256"],"license":m["license"],"licenseURL":CC0,"provider":"Poly Haven" if m["source"].startswith("https://polyhaven.com/") else "see source","changes":"UV mapping and authored scene shading by GS App Labs","uses":[]}
            records[key]["uses"].append({"objectIndex":i,"slot":slot})
    for m in doc.get("vegetation",[]):
        records[(m["source"],m["asset"])]={"kind":"model","asset":m["asset"],"provider":"Poly Haven" if m["source"].startswith("https://polyhaven.com/") else "tevy.dev","source":m["source"],"license":m["license"],"licenseURL":CC0,"sourceFilesSHA256":dict(m["files"]),"changes":"Variant instancing, placement and scale by GS App Labs"+("; rooted wind deformation" if m.get("wind",0)>0 else ""),"placements":len(m["placements"])}
    if "fauna" in doc:
        m=doc["fauna"]
        records[(m["source"],m["asset"])]={"kind":"skeletal model and animation","asset":m["asset"],"provider":"vinish.dev","source":m["source"],"license":"CC-BY-4.0","licenseURL":m["license"],"sha256":m["sha256"],"credit":m["credit"],"changes":"Animated path and framing by GS App Labs","clip":m["clip"]}
    return list(records.values())
