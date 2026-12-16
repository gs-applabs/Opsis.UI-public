"""Prepare an unapproved, hash-pinned local NCNN model-bundle review manifest.
Uses the existing NCNN verifier's schema; does not download, run, or approve models.
"""
import argparse
import re
from pathlib import Path
from asset_registry import safe_path
from ncnn_backend import MODELS, SOURCES
from offline_ai import digest
from release_gate import write_new_json

MAX_FILES = 2048
MAX_BYTES = 4 * 1024**3


def prepare(root, kind, revision, executable, model, model_dir, license_id, license_file,
            model_license, model_license_file, archive_sha256=None):
    root=Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('invalid NCNN snapshot root')
    root=root.resolve()
    if kind not in MODELS or model not in MODELS[kind]:
        raise ValueError('unsupported NCNN model')
    if not isinstance(revision,str) or not re.fullmatch(r'[0-9a-f]{40}',revision):
        raise ValueError('missing pinned source commit')
    if archive_sha256 is not None and (not isinstance(archive_sha256,str) or not re.fullmatch(r'[0-9a-f]{64}',archive_sha256)):
        raise ValueError('invalid supplied archive digest')
    if any(not isinstance(s,str) or not s.strip() for s in (license_id,model_license)):
        raise ValueError('separate code and model license identifiers required')
    exe=safe_path(root,executable)
    expected={'realesrgan':'realesrgan-ncnn-vulkan','rife':'rife-ncnn-vulkan'}[kind]
    if exe.name not in (expected,expected+'.exe'):
        raise ValueError('unexpected executable name')
    if not isinstance(model_dir,str) or not model_dir or ':' in model_dir or '\\' in model_dir:
        raise ValueError('invalid model directory')
    rel=Path(model_dir)
    if rel.is_absolute() or '..' in rel.parts:
        raise ValueError('invalid model directory')
    folder=(root/rel).resolve()
    if not folder.is_relative_to(root) or not folder.is_dir() or (kind=='rife' and folder.name!=model):
        raise ValueError('invalid model directory')
    if not any(folder.glob('*.param')) or not any(folder.glob('*.bin')):
        raise ValueError('missing NCNN model files')
    for file in (license_file,model_license_file):
        p=safe_path(root,file)
        if p.stat().st_size>1024*1024 or not p.read_text(encoding='utf-8').strip():
            raise ValueError('missing or oversized license text')
    paths=[]
    total=0
    for p in sorted(root.rglob('*')):
        if p.is_symlink():
            raise ValueError('bundle symlink')
        if p.is_dir():
            continue
        if not p.is_file():
            raise ValueError('unsupported bundle entry')
        name=p.relative_to(root).as_posix()
        safe_path(root,name)
        size=p.stat().st_size
        paths.append((p,name,size))
        total+=size
        if len(paths)>MAX_FILES or total>MAX_BYTES:
            raise ValueError('bundle inventory exceeds review budget')
    files={}
    for p,name,size in paths:
        files[name]=digest(p)
        if p.stat().st_size!=size or p.is_symlink():
            raise ValueError('bundle changed during inventory')
    return {'kind':kind,'source':SOURCES[kind],'sourceCommit':revision,
            'executable':executable,'model':model,'modelDir':model_dir,
            'license':license_id,'modelLicense':model_license,'licenseFile':license_file,
            'modelLicenseFile':model_license_file,'licenseReviewed':False,'files':files,
            'fileCount':len(files),'totalBytes':total,'suppliedArchiveSHA256':archive_sha256,
            'archiveDigestIndependentlyVerified':False,'actualInference':False,
            'approved':False,'installerEligible':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--kind',choices=MODELS,required=True)
    for name in ('revision','executable','model','model-dir','license-id','license-file','model-license','model-license-file'):
        p.add_argument('--'+name,required=True)
    p.add_argument('--archive-sha256')
    a=p.parse_args()
    if a.manifest.resolve().is_relative_to(a.root.resolve()):
        raise ValueError('manifest must be outside bundle')
    write_new_json(a.manifest,prepare(a.root,a.kind,a.revision,a.executable,a.model,a.model_dir,
        a.license_id,a.license_file,a.model_license,a.model_license_file,a.archive_sha256))
