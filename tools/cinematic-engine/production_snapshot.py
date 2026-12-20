"""Pin and isolate the actual inputs to a production-candidate PlateScene render.

No rights are granted here: a separately trusted manifest is required.
Held/rejected scenes cannot enter production. Never grants media approval.
"""
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
from tempfile import TemporaryDirectory
from review_migration import plain

SHA = re.compile(r'[a-f0-9]{64}')
MAX_JSON = 1024**2
MAX_ASSET = 256*1024**2
MAX_TOTAL = 2*1024**3
SUFFIXES = {'.png','.jpg','.jpeg','.webp','.hdr','.exr','.glb','.stl'}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


@contextmanager
def open_regular(path, limit, expected_size=None):
    """Check the opened object, not just its name, before consuming bytes."""
    path=plain(path)
    prior=path.stat()
    if not stat.S_ISREG(prior.st_mode) or not 0<prior.st_size<=limit:
        raise ValueError('regular input required within byte budget')
    # Nonblocking/no-follow are available on POSIX; on Windows retain the
    # reparse checks and verify the actual handle identity.
    flags=os.O_RDONLY | getattr(os,'O_BINARY',0) | getattr(os,'O_NONBLOCK',0) | getattr(os,'O_NOFOLLOW',0)
    fd=os.open(path,flags)
    with os.fdopen(fd,'rb') as f:
        opened=os.fstat(f.fileno())
        current=plain(path).stat()
        if (not stat.S_ISREG(opened.st_mode) or not 0<opened.st_size<=limit or
                not os.path.samestat(prior,opened) or not os.path.samestat(current,opened) or
                opened.st_size!=prior.st_size or (expected_size is not None and opened.st_size!=expected_size)):
            raise ValueError('input changed before snapshot')
        yield f,opened.st_size
        final=os.fstat(f.fileno())
        if final.st_size!=opened.st_size or final.st_mtime_ns!=opened.st_mtime_ns:
            raise ValueError('input changed during snapshot')


def read_json(path):
    with open_regular(path,MAX_JSON) as (f,size):
        raw=f.read(size+1)
        if len(raw)!=size:raise ValueError('JSON input changed during read')
    if len(raw)>MAX_JSON:raise ValueError('JSON input budget')
    def unique(pairs):
        result={}
        for k,v in pairs:
            if k in result:raise ValueError('duplicate JSON key '+k)
            result[k]=v
        return result
    def invalid(value):raise ValueError('nonfinite JSON value')
    def finite_float(value):
        number=float(value)
        if not math.isfinite(number):raise ValueError('nonfinite JSON value')
        return number
    return raw,json.loads(raw,object_pairs_hook=unique,parse_constant=invalid,parse_float=finite_float)


def asset_path(value):
    if not isinstance(value,str) or not value or len(value)>240 or '\\' in value or ':' in value or any(ord(c)<32 for c in value):
        raise ValueError('invalid asset path')
    p=PurePosixPath(value)
    if p.is_absolute() or p.as_posix()!=value or '..' in p.parts or p.suffix.lower() not in SUFFIXES:
        raise ValueError('asset must be canonical single-file relative path')
    for part in p.parts:
        # Windows reserves devices even with extensions and recognizes the
        # superscript digit aliases. Reject short-name-like components rather
        # than let the staging filesystem reinterpret an authored identity.
        stem=part.split('.')[0].rstrip(' ')
        if part.endswith(('.', ' ')) or any(c in part for c in '<>"|?*~') or re.fullmatch(r'(?i:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[1-9¹²³]|LPT[1-9¹²³])',stem):
            raise ValueError('unsafe Windows asset path')
    return p.as_posix()


def objects(doc):
    todo=[(doc,0)];seen=0
    while todo:
        node,depth=todo.pop();seen+=1
        if depth>40 or seen>100000:raise ValueError('source traversal budget')
        if isinstance(node,dict):
            yield node
            todo.extend((v,depth+1) for v in node.values())
        elif isinstance(node,list):todo.extend((v,depth+1) for v in node)


def referenced_assets(spec):
    result={};aliases={};files=set();directories=set()
    for node in objects(spec):
        if 'path' not in node or 'sha256' not in node:continue
        rel=asset_path(node['path'])
        ref={k:node.get(k) for k in ('sha256','license','provenance')}
        if not isinstance(ref['sha256'],str) or not SHA.fullmatch(ref['sha256']) or any(not isinstance(ref[k],str) or not ref[k].strip() for k in ('license','provenance')):
            raise ValueError('invalid recipe asset identity')
        parts=PurePosixPath(rel).parts
        for i in range(1,len(parts)+1):
            prefix='/'.join(parts[:i]);alias=prefix.casefold()
            if alias in aliases and aliases[alias]!=prefix:raise ValueError('case-colliding asset paths')
            aliases[alias]=prefix
            if i==len(parts):
                if alias in directories:raise ValueError('asset file/directory collision')
                files.add(alias)
            else:
                if alias in files:raise ValueError('asset file/directory collision')
                directories.add(alias)
        if rel in result and result[rel]!=ref:raise ValueError('conflicting recipe asset references')
        result[rel]=ref
        if len(result)>256:raise ValueError('asset count budget')
    if not result:raise ValueError('recipe has no pinned assets')
    return result


@contextmanager
def snapshot(recipe, manifest, manifest_sha256, output_root):
    if not isinstance(manifest_sha256,str) or not SHA.fullmatch(manifest_sha256):
        raise ValueError('externally pinned source manifest required')
    raw,doc=read_json(manifest)
    if digest(raw)!=manifest_sha256 or not isinstance(doc,dict) or set(doc)!={'schema','sceneId','recipeSHA256','assets'} or type(doc['schema']) is not int or doc['schema']!=1:
        raise ValueError('source manifest mismatch')
    scene=doc['sceneId']
    if not isinstance(scene,str) or not re.fullmatch(r'cinematic-[0-9]{2}',scene):
        raise ValueError('invalid production scene identity')
    queue_raw,q=read_json(Path(__file__).with_name('production-queue.json'))
    matches=[s for s in q['scenes'] if s['id']==scene]
    if len(matches)!=1:raise ValueError('unknown scene')
    entry=matches[0];state=entry['state']
    if entry.get('excludedFromInstaller') or entry.get('excludedFromProductionUntilReview') or not (state=='awaiting-source-assets' or state.startswith('approved-')):
        raise ValueError('production scene is held or rejected')
    recipe=plain(recipe)
    raw_recipe,spec=read_json(recipe)
    if digest(raw_recipe)!=doc['recipeSHA256'] or not isinstance(spec,dict):raise ValueError('recipe pin mismatch')
    refs=referenced_assets(spec);declared=doc['assets']
    if not isinstance(declared,dict) or set(declared)!=set(refs):raise ValueError('manifest must cover exact recipe asset paths')
    sizes={};total=0
    for rel,ref in refs.items():
        review=declared[rel]
        if (not isinstance(review,dict) or set(review)!={'sha256','license','provenance','rightsReviewed','rightsEvidence'} or
                any(review[k]!=v for k,v in ref.items()) or review['rightsReviewed'] is not True or
                not isinstance(review['rightsEvidence'],str) or not review['rightsEvidence'].strip()):
            raise ValueError('source review mismatch: '+rel)
        path=plain(recipe.parent/rel);st=path.stat()
        if not stat.S_ISREG(st.st_mode) or not 0<st.st_size<=MAX_ASSET:raise ValueError('invalid asset size: '+rel)
        sizes[rel]=st.st_size;total+=st.st_size
        if total>MAX_TOTAL:raise ValueError('source snapshot byte budget')
    output_root=plain(output_root)
    if not output_root.is_dir() or shutil.disk_usage(output_root).free<total+1024**3:
        raise RuntimeError('insufficient source/render staging disk')
    with TemporaryDirectory(prefix='.opsis-source-',dir=output_root) as tmp:
        assets=Path(tmp)/'inputs';assets.mkdir()
        path=assets/'__opsis_recipe__.json';path.write_bytes(raw_recipe)
        for rel,ref in refs.items():
            src=plain(recipe.parent/rel);dst=assets/rel;dst.parent.mkdir(parents=True,exist_ok=True)
            h=hashlib.sha256();count=0
            with open_regular(src,MAX_ASSET,sizes[rel]) as (f,_),dst.open('xb') as out:
                while True:
                    data=f.read(1024**2)
                    if not data:break
                    count+=len(data)
                    if count>sizes[rel]:raise ValueError('asset changed during snapshot')
                    h.update(data);out.write(data)
            if count!=sizes[rel] or h.hexdigest()!=ref['sha256']:
                raise ValueError('asset snapshot digest mismatch: '+rel)
            if dst.suffix.lower()=='.glb':
                from gltf_container import parse_glb
                gltf,_=parse_glb(dst)
                if any('uri' in node for node in objects(gltf)):
                    raise ValueError('external or URI-backed GLB resources not admitted')
        yield path,{'sceneId':scene,'sourceManifestSHA256':manifest_sha256,
                    'recipeSHA256':doc['recipeSHA256'],'productionQueueSHA256':digest(queue_raw),'sourceAssets':declared,
                    'sourceBytes':total,'sourceSnapshotVerified':True,
                    'approved':False,'installerEligible':False,'productionEligible':False,
                    'manualVisualReviewRequired':True}
