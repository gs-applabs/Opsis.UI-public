"""Read-only playback selection from canonical masters and separately reviewed derivatives."""
from pathlib import Path
import math
from asset_registry import admit_approved_media
from low_end_policy import choose_probe_profile, PROFILES
from playback_variant import probe, validate, digest, MAX_BYTES


def checked_file(path):
    p = Path(path).absolute()
    if p.is_symlink() or not p.is_file() or p.suffix.lower() != '.webm' or not 0 < p.stat().st_size <= MAX_BYTES:
        raise ValueError('invalid playback file')
    return p


def plan(queue, scene, master, master_approval, variants, measurements, ram, cpus, *, battery_saver=False, prefer_4k=False, ffprobe='ffprobe'):
    """Trusted caller supplies the approval records and this machine's decode measurements.

    No settings are written. A review is for playback trials only; it is not release
    approval. A native consumer must reverify the selected digest before opening it.
    """
    if not isinstance(variants, (list, tuple)) or len(variants) > len(PROFILES):
        raise ValueError('invalid variant inventory')
    # Validate every measurement, including unavailable profiles. 4K remains opt-in.
    if type(prefer_4k) is not bool or not isinstance(measurements, dict):
        raise ValueError('invalid playback policy')
    high = (3840,2160,60)
    speed = measurements.get(high,0)
    if isinstance(speed,bool) or not isinstance(speed,(int,float)) or not math.isfinite(speed) or speed<0:
        raise ValueError('invalid 4K measurement')
    ordinary = {k:v for k,v in measurements.items() if k != high}
    choose_probe_profile(ram,cpus,ordinary,battery_saver=battery_saver)
    master = checked_file(master)
    sha = admit_approved_media(queue,scene,master,master_approval)['sha256']
    doc = probe(master,ffprobe)
    if len(doc['streams']) != 1:
        raise ValueError('invalid master stream count')
    s = doc['streams'][0]
    profile = (s['width'],s['height'],60)
    if profile not in ((1920,1080,60),(3840,2160,60)):
        raise ValueError('unsupported master profile')
    duration = float(doc['format']['duration'])
    if not math.isfinite(duration) or not 29.98 <= duration <= 60.02:
        raise ValueError('invalid master duration')
    seconds = round(duration)
    validate(doc,profile,seconds)
    del doc
    if digest(master) != sha:
        raise ValueError('master changed')
    available = {profile:(master,sha,'canonical-master')}
    for item in variants:
        path = checked_file(item['path'])
        review = item['review']
        if (review.get('scope') != 'playback-trial-only' or review.get('approvedForPlaybackTrial') is not True
                or review.get('sceneId') != scene or review.get('sourceSHA256') != sha):
            raise ValueError('separate playback review required')
        candidate = tuple(review['profile'])
        if candidate not in PROFILES or any(type(x) is not int for x in candidate) or candidate in available:
            raise ValueError('duplicate or unsupported reviewed profile')
        media_sha = digest(path)
        if media_sha != review.get('mediaSHA256') or media_sha == sha:
            raise ValueError('reviewed derivative digest mismatch')
        validate(probe(path,ffprobe),candidate,seconds)
        if digest(path) != media_sha:
            raise ValueError('derivative changed')
        available[candidate] = (path,media_sha,'reviewed-playback-derivative')
    if admit_approved_media(queue,scene,master,master_approval)['sha256'] != sha:
        raise ValueError('canonical approval changed')
    policy = choose_probe_profile(ram,cpus,{k:v for k,v in ordinary.items() if k in available},battery_saver=battery_saver)
    if (prefer_4k and not battery_saver and profile == high and type(ram) is int
            and ram >= 4*1024**3 and type(cpus) is int and cpus >= 4 and speed >= 75):
        policy.update(mode='video-trial',candidateProfile=list(high),
                      reason='measured 4K decode headroom; native playback unverified')
    result = {**policy,'schema':1,'sceneId':scene,'canonicalSHA256':sha,'canonicalProfile':list(profile),'availableProfiles':[list(p) for p in (high,*PROFILES) if p in available],
              'selectedMedia':None,'installerEligible':False,'reverifyBeforeOpen':True}
    if policy['candidateProfile'] is not None:
        path,media_sha,kind = available[tuple(policy['candidateProfile'])]
        if digest(path) != media_sha:
            raise ValueError('selected media changed')
        result['selectedMedia'] = {'uri':path.resolve().as_uri(),'sha256':media_sha,'kind':kind}
    return result
