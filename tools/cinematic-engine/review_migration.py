"""Single-writer, disposable review-package migration. Never a live installer."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat

from asset_registry import admit_approved_media
from safe_runner import require_new_paths, publish_outputs

MARKER = '.opsis-migration-r88'
FILES = ('wallpaper.webm', 'poster.webp', 'index.html', 'opsis-wallpaper.json')
PAGE = b'<!doctype html><meta charset="utf-8"><video src="wallpaper.webm" autoplay muted loop playsinline></video>'
LIMITS = dict(zip(FILES, (512*1024**2, 16*1024**2, 4096, 65536)))


def plain(path):
    p = Path(os.path.abspath(path))
    for q in (p, *p.parents):
        if q.is_symlink() or (q.exists() and getattr(q.stat(), 'st_file_attributes', 0) & 1024):
            raise ValueError('unsafe link or reparse point')
    return p


def init(root):
    root = plain(root)
    require_new_paths((root,))
    root.mkdir()
    (root/MARKER).write_text('isolated-review-only', encoding='ascii')
    (root/'wallpapers/packs/opsis-100').mkdir(parents=True)
    (root/'transactions').mkdir()
    return root


def locations(root, scene):
    root = plain(root)
    marker = plain(root/MARKER)
    if not marker.is_file() or marker.read_text(encoding='ascii') != 'isolated-review-only' or (root/'Opsis.exe').exists():
        raise ValueError('disposable R88 sandbox required')
    if not isinstance(scene,str) or not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,79}',scene) or scene.replace('-','').replace('_','') in ('athens','ancientathens','ancientathenscore'):
        raise ValueError('invalid scene')
    for part in ('wallpapers','wallpapers/packs','wallpapers/packs/opsis-100','transactions'):
        if not plain(root/part).is_dir():raise ValueError('missing sandbox directory')
    dest=plain(root/'wallpapers/packs/opsis-100'/scene);tx=plain(root/'transactions'/scene)
    return dest,tx


def inventory(folder,scene):
    folder=plain(folder)
    if not folder.is_dir() or set(p.name for p in folder.iterdir())!=set(FILES):raise ValueError('package inventory mismatch')
    result={}
    for name in FILES:
        p=plain(folder/name)
        if not stat.S_ISREG(p.stat().st_mode) or not 0<p.stat().st_size<=LIMITS[name]:raise ValueError('invalid package file or size')
        with p.open('rb') as f:result[name]=hashlib.file_digest(f,'sha256').hexdigest()
    if (folder/'index.html').read_bytes()!=PAGE or json.loads((folder/'opsis-wallpaper.json').read_text(encoding='utf-8')).get('WallpaperId')!=scene:raise ValueError('package identity mismatch')
    return result


def check_map(m):
    if not isinstance(m,dict) or set(m)!=set(FILES) or any(not isinstance(v,str) or not re.fullmatch(r'[a-f0-9]{64}',v) for v in m.values()):raise ValueError('trusted inventory required')


def prepare(root,scene,candidate,old,new,queue,approval):
    """The caller supplies separately trusted exact old/new inventories. No approvals created."""
    check_map(old);check_map(new)
    if old==new:raise ValueError('same package')
    dest,tx=locations(root,scene);candidate=plain(candidate)
    require_new_paths((tx,))
    if inventory(dest,scene)!=old or inventory(candidate,scene)!=new:raise ValueError('input digest mismatch')
    admit_approved_media(queue,scene,candidate/'wallpaper.webm',approval)
    if candidate.is_relative_to(Path(root).absolute()):raise ValueError('candidate must be external to sandbox')
    if shutil.disk_usage(tx.parent).free<sum((candidate/n).stat().st_size for n in FILES)+64*1024**2:raise RuntimeError('insufficient staging disk')
    tx.mkdir();stage=tx/'candidate';stage.mkdir()
    for name in FILES:
        with (candidate/name).open('rb') as src,(stage/name).open('xb') as out:
            remaining=LIMITS[name]+1
            while remaining:
                data=src.read(min(remaining,1024**2))
                if not data:break
                out.write(data);remaining-=len(data)
            out.flush();os.fsync(out.fileno())
    if inventory(stage,scene)!=new or inventory(dest,scene)!=old:raise ValueError('source changed during preparation')
    admit_approved_media(queue,scene,stage/'wallpaper.webm',approval)
    receipt={'schema':1,'scope':'isolated-review-only','scene':scene,'old':old,'new':new}
    tmp=tx/'receipt.tmp'
    with tmp.open('x',encoding='utf-8') as f:json.dump(receipt,f);f.flush();os.fsync(f.fileno())
    publish_outputs(((tmp,tx/'receipt.json'),));tmp.unlink()
    return receipt


def recover(root,scene,old,new,queue,approval,*,rollback=False,checkpoint=lambda phase:None):
    """After writer exit only. Trusted inventories must be supplied again; no destructive cleanup.

    Directory moves are same-volume and require absent targets. This harness assumes a
    private single-writer sandbox, not concurrent live processes or power-loss durability.
    """
    check_map(old);check_map(new)
    dest,tx=locations(root,scene);receipt=plain(tx/'receipt.json')
    if not receipt.is_file() or receipt.stat().st_size>8192:raise ValueError('incomplete transaction')
    if json.loads(receipt.read_text(encoding='utf-8'))!={'schema':1,'scope':'isolated-review-only','scene':scene,'old':old,'new':new}:raise ValueError('receipt mismatch')
    stage,backup=plain(tx/'candidate'),plain(tx/'previous')
    def state(p):
        if not p.exists():return None
        inv=inventory(p,scene)
        if inv==old:return 'old'
        if inv==new:return 'new'
        raise ValueError('unexpected package digest')
    def move(src,target,phase):
        require_new_paths((target,));os.rename(src,target);checkpoint(phase)
    shape=(state(dest),state(stage),state(backup))
    if shape not in (('old','new',None),(None,'new','old'),('new',None,'old')):raise ValueError('unexpected migration state')
    if rollback:
        if shape==('new',None,'old'):move(dest,stage,'new-retained');shape=(None,'new','old')
        if shape==(None,'new','old'):move(backup,dest,'old-restored')
        if state(dest)!='old' or state(stage)!='new' or state(backup) is not None:raise RuntimeError('rollback validation failed')
        return {'state':'rolled-back','previousRetained':True,'candidateRetained':True,'liveInstallerCertified':False}
    # Revocation blocks publication even if the previous package has already been moved.
    admit_approved_media(queue,scene,(dest if shape[0]=='new' else stage)/'wallpaper.webm',approval)
    if shape==('old','new',None):move(dest,backup,'previous-retained');shape=(None,'new','old')
    if shape==(None,'new','old'):
        admit_approved_media(queue,scene,stage/'wallpaper.webm',approval)
        move(stage,dest,'candidate-published')
    if state(dest)!='new' or state(backup)!='old' or state(stage) is not None:raise RuntimeError('migration validation failed')
    return {'state':'committed','previousRetained':True,'candidateRetained':True,'liveInstallerCertified':False}
