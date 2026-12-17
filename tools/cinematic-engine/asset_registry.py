"""Offline, pinned asset admission. No network downloads or implicit license grants."""
import argparse, hashlib, json, re, stat
from pathlib import Path

SHA1 = re.compile(r"[0-9a-f]{40}")
SHA256 = re.compile(r"[0-9a-f]{64}")

def safe_path(root, relative):
    root = Path(root).resolve()
    p = Path(relative)
    if p.is_absolute() or '..' in p.parts or '\\' in str(relative) or ':' in str(relative):
        raise ValueError(f'unsafe asset path: {relative}')
    out = (root / p).resolve()
    if not out.is_relative_to(root) or not out.is_file():
        raise ValueError(f'missing or unsafe asset: {relative}')
    return out

def git_blob(path):
    with Path(path).open('rb') as f:
        h = hashlib.sha1(f'blob {Path(path).stat().st_size}\0'.encode())
        for chunk in iter(lambda: f.read(1024*1024), b''): h.update(chunk)
    return h.hexdigest()

def verify_catalog(root, catalog):
    items = json.loads(Path(catalog).read_text(encoding='utf-8'))['assets']
    ids, paths, report = set(), set(), []
    for item in items:
        if not item['id'] or item['id'] in ids: raise ValueError('duplicate/empty asset ID')
        path = safe_path(root, item['path'])
        if path in paths: raise ValueError('duplicate asset path')
        ids.add(item['id']); paths.add(path)
        if not SHA1.fullmatch(item['gitBlobSHA1']) or git_blob(path) != item['gitBlobSHA1']:
            raise ValueError(f'asset digest mismatch: {item["id"]}')
        if not SHA1.fullmatch(item['sourceCommit']) or not item['source'].startswith('https://') or not item['license'] or not item['attribution']:
            raise ValueError('incomplete provenance')
        license_file = safe_path(root, item['licenseFile'])
        if not license_file.read_text(encoding='utf-8').strip(): raise ValueError('empty license')
        if item['scope'] != 'test-fixture' or item.get('installerEligible') is not False:
            raise ValueError('this registry permits test fixtures only; no release authorization')
        report.append({'id':item['id'],'gitBlobSHA1':item['gitBlobSHA1'],'scope':item['scope'],'installerEligible':False})
    return {'verifiedAssets':report,'automaticLicenseApproval':False}

def admit_approved_media(queue, scene_id, path, approval):
    """Verify already-approved content; never grants approval or writes installer files."""
    scenes=json.loads(Path(queue).read_text(encoding='utf-8'))['scenes']
    matches=[s for s in scenes if s['id']==scene_id]
    if len(matches)!=1: raise ValueError('unknown or duplicate scene ID')
    scene=matches[0]
    if scene.get('finalApproved') is not True or not scene['state'].startswith('approved-') or scene.get('excludedFromInstaller') or scene.get('excludedFromProductionUntilReview'):
        raise ValueError('scene not approved for packaging')
    if approval.get('sceneId')!=scene_id or approval.get('approved') is not True: raise ValueError('approval mismatch')
    expected=approval.get('mediaSHA256','')
    if not SHA256.fullmatch(expected): raise ValueError('missing approved media digest')
    canonical=scene.get('validation',{}).get('sha256','')
    if not SHA256.fullmatch(canonical) or expected!=canonical: raise ValueError('approval differs from canonical media digest')
    path=Path(path).absolute()
    if path.suffix.lower()!='.webm': raise ValueError('expected WebM')
    for part in (path,*path.parents):
        if part.is_symlink() or (part.exists() and getattr(part.stat(),'st_file_attributes',0)&1024):
            raise ValueError('unsafe media link or reparse point')
    if not path.is_file() or not stat.S_ISREG(path.stat().st_mode) or path.stat().st_size<=0:
        raise ValueError('approved media must be a nonempty regular file')
    with path.open('rb') as f: digest=hashlib.file_digest(f,'sha256').hexdigest()
    if digest!=expected: raise ValueError('approved media digest mismatch')
    return {'sceneId':scene_id,'sha256':digest,'approvalVerified':True,'nativeInstallerCertified':False}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path(__file__).parent);p.add_argument('--catalog',type=Path);a=p.parse_args()
    print(json.dumps(verify_catalog(a.root,a.catalog or a.root/'asset-catalog-r10.json'),indent=2))
