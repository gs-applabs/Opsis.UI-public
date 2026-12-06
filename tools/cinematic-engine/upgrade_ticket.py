"""Export a user-selected, digest-bound local playback trial ticket for Desktop.

The ticket is a handoff, not a signature, license grant or production approval.
Only trusted operators should retain and distribute it. Never write settings.
"""
import json
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import url2pathname
from wallpaper_upgrade import select, check_source, fingerprint
from review_migration import plain
from playback_variant import digest, MAX_BYTES


def export_trial(source, review, output, **selection):
    source=check_source(source,review)
    if review['kind'] not in ('page','image','video'):
        raise ValueError('built-in mode binding requires separate host review')
    if selection.get('choice')!='enhanced':
        raise ValueError('explicit enhanced trial required')
    output=plain(output)
    if not output.name.endswith('-TRIAL.json') or not output.parent.is_dir():
        raise ValueError('explicit trial ticket filename required')
    bundle=plain(selection['bundle'])
    if output.is_relative_to(bundle) or output.is_relative_to(source):
        raise ValueError('ticket must be outside the original and bundle')
    if output.exists(): raise FileExistsError(output)
    result=select(source,review,**selection)
    playback=result['playback'];media=playback.get('selectedMedia')
    if playback['mode']!='video-trial' or not media:raise ValueError('no eligible reviewed video')
    uri=urlparse(media['uri'])
    if uri.scheme!='file' or uri.netloc or uri.query or uri.fragment:raise ValueError('local file required')
    path=plain(url2pathname(uri.path))
    if not path.is_relative_to(bundle) or path.suffix.lower()!='.webm' or not path.is_file() or not 0<path.stat().st_size<=MAX_BYTES or digest(path)!=media['sha256']:
        raise ValueError('candidate digest or location mismatch')
    if fingerprint(bundle)!=selection['bundle_fingerprint'] or fingerprint(source)!=review['sourceFingerprint']:
        raise ValueError('source or bundle changed during export')
    original=source/'index.html' if review['kind']=='page' else source
    ticket={'schema':1,'scope':'desktop-session-trial-only','collection':review['collection'],'wallpaperId':review['wallpaperId'],'mode':{'page':'Page','image':'Image','video':'Video'}[review['kind']], 'originalPath':str(original),'originalFingerprint':review['sourceFingerprint'],'candidatePath':str(path),'candidateSHA256':media['sha256'],'candidateBytes':path.stat().st_size,'profile':playback['candidateProfile'],'bundleFingerprint':selection['bundle_fingerprint'],'productionEligible':False}
    with output.open('x',encoding='utf-8') as f:json.dump(ticket,f,indent=2);f.write('\n')
    return ticket


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('request',type=Path);a=p.parse_args()
    r=json.loads(a.request.read_text(encoding='utf-8'))
    entries=r.pop('measurements',[]);r['measurements']={tuple(x['profile']):x['fps'] for x in entries}
    if len(entries)!=len(r['measurements']):raise ValueError('duplicate measurements')
    print(json.dumps(export_trial(**r),indent=2))
