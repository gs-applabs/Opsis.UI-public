"""Read-only per-monitor playback intent for one canonical approved wallpaper."""
from display_quality import playback_plan, PRODUCTION_SIZES


def plan_monitors(intent, source_size, monitors, low_power=False):
    """Plan presentation only; never writes settings or claims native playback.

    Source size must come from an actual release-gate report for the same digest.
    Monitor dimensions must be physical pixels, not DPI-scaled WPF units.
    """
    if intent.get('approvalVerified') is not True or intent.get('settingsWritten') is not False:
        raise ValueError('expected read-only approved playback intent')
    if tuple(source_size) not in PRODUCTION_SIZES:
        raise ValueError('unsupported canonical source size')
    if not isinstance(monitors, (list, tuple)) or not 1 <= len(monitors) <= 32:
        raise ValueError('expected 1..32 monitors')
    seen = set()
    plans = []
    for monitor in monitors:
        name = monitor['id']
        if not isinstance(name, str) or not name.strip() or name in seen:
            raise ValueError('empty or duplicate monitor ID')
        seen.add(name)
        plan = playback_plan(monitor['pixels'], [source_size], low_power)
        plans.append({'monitorId': name, **plan})
    return {'schema': 1, 'sceneId': intent['sceneId'],
            'canonicalSHA256': intent['canonicalSHA256'],
            'monitors': plans, 'settingsWritten': False,
            'nativePlaybackCertified': False, 'dynamicFpsImplemented': False}


def approved_monitor_intent(queue, scene_id, media, approval, monitors, low_power=False):
    """Revalidate canonical approval and actual production profile before planning."""
    from host_playback_contract import playback_intent
    from release_gate import certify
    report = certify(queue, scene_id, media, approval)
    intent = playback_intent(queue, scene_id, media, approval)
    if (report.get('technicalPass') is not True or report.get('approvalVerified') is not True
            or report['canonicalSHA256'] != intent['canonicalSHA256']):
        raise ValueError('release report does not match canonical playback intent')
    return plan_monitors(intent, (report['width'], report['height']), monitors, low_power)
