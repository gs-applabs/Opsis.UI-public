"""Offline Standard/Add-on upgrade bundles. No live settings or installation changes."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from asset_registry import admit_approved_media
from playback_variant import derive, digest, probe, validate, MAX_BYTES
from low_end_policy import PROFILES
from review_migration import plain, PAGE, inventory
from safe_runner import require_new_paths
from reviewed_playback import plan


def fingerprint(source):
    """Hash the actual original files, not just an old catalog description."""
    root = plain(source)
    files = {}; total = 0; seen = set()
    if not root.exists(): raise ValueError('original missing')
    for p in (root.rglob('*') if root.is_dir() else [root]):
        p = plain(p)
        rel = p.relative_to(root).as_posix() if root.is_dir() else root.name
        if len(seen) >= 4000 or rel.casefold() in seen or any(c in rel for c in ('\\', ':')):
            raise ValueError('unsupported source inventory')
        seen.add(rel.casefold())
        if p.is_dir(): continue
        if not p.is_file(): raise ValueError('nonregular source')
        size = p.stat().st_size; total += size
        if size > MAX_BYTES or total > 2*1024**3: raise ValueError('source inventory budget')
        files[rel] = {'bytes':size,'sha256':digest(p)}
    if not files: raise ValueError('empty source')
    return hashlib.sha256(json.dumps(files,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def check_source(source, review):
    source = plain(source)
    if (review.get('collection') not in ('standard','add-on') or
            review.get('kind') not in ('video','image','page','builtin') or
            not isinstance(review.get('wallpaperId'),str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}',review['wallpaperId']) or
            review.get('approvedForPreparation') is not True or review.get('rightsReviewed') is not True or
            not isinstance(review.get('rightsEvidence'),str) or not review['rightsEvidence'].strip()):
        raise ValueError('explicit source identity and rights review required')
    if fingerprint(source) != review.get('sourceFingerprint'): raise ValueError('original changed')
    kind=review['kind']
    if kind=='page' and (not source.is_dir() or not plain(source/'index.html').is_file()): raise ValueError('page entry missing')
    if kind in ('video','image') and not source.is_file(): raise ValueError('expected original file')
    return source


def prepare(source, review, queue, approval, master, output, profiles=(), *, ffmpeg='ffmpeg', ffprobe='ffprobe', timeout=120):
    """Create a side-by-side review bundle; never replace the original or grant rights."""
    source=check_source(source,review); master=plain(master); output=plain(output)
    require_new_paths((output,))
    if not output.parent.is_dir() or output.is_relative_to(source) or master.is_relative_to(output): raise ValueError('separate output directory required')
    if type(timeout) is not int or not 1<=timeout<=600: raise ValueError('invalid timeout')
    profiles=tuple(tuple(p) for p in profiles)
    if len(set(profiles))!=len(profiles) or any(p not in PROFILES or any(type(x) is not int for x in p) for p in profiles): raise ValueError('invalid derivative profiles')
    action=review.get('action'); scene=review.get('sceneId')
    if action not in ('optimize','remaster'): raise ValueError('invalid upgrade action')
    if action=='optimize' and (review['kind']!='video' or source!=master): raise ValueError('optimization requires same original video')
    if action=='remaster' and review['kind'] in ('page','builtin') and review.get('interactiveTradeoffAccepted') is not True:
        raise ValueError('interactive replacement requires explicit review')
    if not master.is_file() or not 0<master.stat().st_size<=MAX_BYTES: raise ValueError('master size')
    expected=admit_approved_media(queue,scene,master,approval)['sha256']
    if expected!=review.get('masterSHA256'): raise ValueError('replacement review digest mismatch')
    if shutil.disk_usage(output.parent).free < (len(profiles)+2)*MAX_BYTES+64*1024**2: raise RuntimeError('insufficient bundle disk')
    with tempfile.TemporaryDirectory(prefix='.opsis-upgrade-',dir=output.parent) as tmp:
        stage=Path(tmp)/'bundle';stage.mkdir();pack=stage/'enhanced';pack.mkdir();variants=stage/'variants';variants.mkdir()
        copied=pack/'wallpaper.webm'
        with master.open('rb') as f,copied.open('xb') as out:
            remaining=MAX_BYTES+1
            while remaining:
                chunk=f.read(min(remaining,1024**2))
                if not chunk:break
                out.write(chunk);remaining-=len(chunk)
        if copied.stat().st_size>MAX_BYTES or digest(copied)!=expected: raise ValueError('master snapshot mismatch')
        doc=probe(copied,ffprobe,timeout);s=doc['streams'][0];profile=(s['width'],s['height'],60)
        if profile not in ((1920,1080,60),(3840,2160,60)):raise ValueError('unsupported master resolution')
        seconds=round(float(doc['format']['duration']))
        if not 30<=seconds<=60:raise ValueError('invalid master duration')
        validate(doc,profile,seconds);del doc
        subprocess.run([str(ffmpeg),'-v','error','-xerror','-nostdin','-n','-hwaccel','none','-threads','2','-protocol_whitelist','file,pipe','-i',str(copied),'-frames:v','1','-vf','scale=640:360:flags=lanczos','-c:v','libwebp','-quality','90',str(pack/'poster.webp')],check=True,timeout=timeout,stdin=subprocess.DEVNULL)
        (pack/'index.html').write_bytes(PAGE)
        (pack/'opsis-wallpaper.json').write_text(json.dumps({'WallpaperId':review['wallpaperId'],'Name':review['wallpaperId']+' — Cinematic candidate','Description':'Offline review candidate; original retained','Properties':[]},ensure_ascii=False),encoding='utf-8')
        package=inventory(pack,review['wallpaperId']);derived=[]
        for p in profiles:
            if p==profile:continue
            path=variants/(f'{p[0]}x{p[1]}-{p[2]}-PLAYBACK-CANDIDATE.webm')
            record=derive(queue,scene,copied,approval,path,p,ffmpeg=ffmpeg,ffprobe=ffprobe,timeout=timeout)
            derived.append({'path':path.relative_to(stage).as_posix(),'profile':list(p),'sha256':record['mediaSHA256']})
        check_source(source,review)
        if digest(master)!=expected or admit_approved_media(queue,scene,copied,approval)['sha256']!=expected:raise ValueError('master changed')
        report={'schema':1,'collection':review['collection'],'wallpaperId':review['wallpaperId'],'kind':review['kind'],'action':action,'sceneId':scene,'sourceFingerprint':review['sourceFingerprint'],'masterSHA256':expected,'masterProfile':list(profile),'package':package,'variants':derived,'originalRetained':True,'activationRequired':True,'productionEligible':False,'installerEligible':False,'settingsWritten':False,'interactiveReplacement':review['kind'] in ('page','builtin')}
        (stage/'upgrade.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        bundle_pin=fingerprint(stage)
        require_new_paths((output,));stage.rename(output)
    return {**report,'bundleFingerprint':bundle_pin}


def select(source, review, *, choice, bundle=None, bundle_fingerprint=None, queue=None, approval=None, variant_reviews=(), measurements=None, ram=None, cpus=None, battery_saver=False, prefer_4k=False, ffprobe='ffprobe'):
    """Read-only activation proposal. Original choice does not depend on candidate health."""
    source=check_source(source,review)
    base={'wallpaperId':review['wallpaperId'],'collection':review['collection'],'settingsWritten':False,'nativePlaybackCertified':False,'reverifyBeforeOpen':True}
    if choice=='original':
        uri=None if review['kind']=='builtin' else (source/'index.html' if review['kind']=='page' else source).as_uri()
        return {**base,'choice':'original','uri':uri,'sourceFingerprint':review['sourceFingerprint']}
    if choice!='enhanced' or bundle is None:raise ValueError('explicit choice required')
    bundle=plain(bundle)
    if fingerprint(bundle)!=bundle_fingerprint:raise ValueError('bundle digest mismatch')
    receipt=json.loads((bundle/'upgrade.json').read_text(encoding='utf-8'))
    for key in ('collection','wallpaperId','kind','action','sceneId','sourceFingerprint','masterSHA256'):
        if receipt[key]!=review[key]:raise ValueError('upgrade receipt mismatch')
    if inventory(bundle/'enhanced',review['wallpaperId'])!=receipt['package'] or receipt['package']['wallpaper.webm']!=review['masterSHA256']:raise ValueError('package changed')
    available={x['sha256']:x for x in receipt['variants']};items=[]
    for item in variant_reviews:
        x=available.get(item.get('mediaSHA256'))
        if x is None or x['profile']!=item.get('profile'):raise ValueError('review not in bundle')
        path=plain(bundle/x['path'])
        if not path.is_relative_to(bundle/'variants'):raise ValueError('unsafe derivative path')
        items.append({'path':path,'review':item})
    master=bundle/'enhanced/wallpaper.webm';measurements={} if measurements is None else measurements
    result=plan(queue,review['sceneId'],master,approval,items,measurements,ram,cpus,battery_saver=battery_saver,prefer_4k=prefer_4k,ffprobe=ffprobe)
    if receipt['masterProfile'] != result['canonicalProfile']:
        raise ValueError('master profile does not match decoded media')
    if fingerprint(bundle)!=bundle_fingerprint:raise ValueError('bundle changed during selection')
    return {**base,'choice':'enhanced','playback':result,'originalRetained':True}


if __name__ == '__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    f=sub.add_parser('fingerprint');f.add_argument('source',type=Path)
    for name in ('prepare','select'):
        q=sub.add_parser(name);q.add_argument('request',type=Path,help='trusted operator JSON request; not a bundle-supplied approval')
    a=p.parse_args()
    if a.command=='fingerprint':print(fingerprint(a.source))
    else:
        request=json.loads(a.request.read_text(encoding='utf-8'))
        if a.command=='select' and 'measurements' in request:
            entries=request['measurements'];request['measurements']={tuple(x['profile']):x['fps'] for x in entries}
            if len(entries)!=len(request['measurements']):raise ValueError('duplicate measurements')
        print(json.dumps((prepare if a.command=='prepare' else select)(**request),indent=2))
