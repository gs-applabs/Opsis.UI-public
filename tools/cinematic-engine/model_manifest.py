"""Prepare hash-pinned local model inventory; never download or grant license approval."""
import argparse, json, re
from pathlib import Path
from offline_ai import digest, verify_model
from asset_registry import safe_path
from release_gate import write_new_json
from tensor_structure import inspect_safetensors
from shard_index import verify_shard_indexes

ALLOWED={".json",".safetensors",".model",".txt",".md",".tiktoken",".vocab",".merges",".jinja"}
def prepare(root,source,revision,license_id,license_file):
    root=Path(root)
    if root.is_symlink() or not root.is_dir():raise ValueError("invalid snapshot root")
    if not source.startswith("https://") or not re.fullmatch(r"[0-9a-f]{40}",revision) or not license_id.strip():
        raise ValueError("missing pinned provenance")
    if not safe_path(root,license_file).read_text(encoding="utf-8").strip():
        raise ValueError("empty license")
    files={};tensors={}
    for p in sorted(root.rglob("*")):
        if p.is_symlink():raise ValueError("snapshot symlink")
        if p.is_dir():continue
        rel=p.relative_to(root).as_posix()
        if not p.is_file() or p.suffix.lower() not in ALLOWED:
            raise ValueError("unsupported snapshot file: "+rel)
        safe_path(root,rel)
        if p.suffix.lower()==".safetensors":tensors[rel]=inspect_safetensors(p)
        files[rel]=digest(p)
    if not tensors:raise ValueError("no structurally checked safetensors")
    idx=json.loads(safe_path(root,"model_index.json").read_text(encoding="utf-8"))
    if idx.get("_class_name") not in {"LTXPipeline","LTXImageToVideoPipeline"}:
        raise ValueError("incompatible model index")
    return {"pipeline":"LTXImageToVideoPipeline","source":source,"sourceCommit":revision,
            "license":license_id,"licenseFile":license_file,"licenseReviewed":False,
            "files":files,"structuralTensorChecks":tensors,"shardIndexChecks":verify_shard_indexes(root,files)}

def verify_prepared(root,manifest):
    doc=verify_model(root,manifest)
    for rel in doc["files"]:
        if Path(rel).suffix.lower() not in ALLOWED:raise ValueError("unsupported snapshot file")
        if Path(rel).suffix.lower()==".safetensors":inspect_safetensors(safe_path(root,rel))
    verify_shard_indexes(root,doc['files'])
    return doc

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model",type=Path,required=True)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--source",required=True);p.add_argument("--revision",required=True)
    p.add_argument("--license",required=True);p.add_argument("--license-file",required=True)
    a=p.parse_args()
    if a.manifest.resolve().is_relative_to(a.model.resolve()):raise ValueError("manifest must be outside snapshot")
    write_new_json(a.manifest,prepare(a.model,a.source,a.revision,a.license,a.license_file))
