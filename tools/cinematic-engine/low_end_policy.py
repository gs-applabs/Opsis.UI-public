"""Read-only CPU playback diagnostic policy, not production admission."""
import math
from numbers import Real

MIB = 1024**2
PROFILES = ((1920, 1080, 60), (1920, 1080, 30), (1280, 720, 30), (960, 540, 24))
# Conservative initial eligibility thresholds, not measured peak memory.
MIN_RAM = dict(zip(PROFILES, (2048*MIB, 1536*MIB, 1024*MIB, 768*MIB)))


def choose_probe_profile(available_ram, logical_cpus, measurements, *, battery_saver=False):
    """Suggest a next CPU playback trial using measured synthetic decode headroom.

    measurements maps exact profile tuples to decoded FPS; no hardware claim,
    actual video approval, or native playback certification is implied.
    Unknown memory, CPU count or missing evidence fails closed to static mode.
    """
    if type(battery_saver) is not bool:
        raise ValueError('battery_saver must be bool')
    if not isinstance(measurements, dict):
        raise ValueError('measurements must be a mapping')
    for key, value in measurements.items():
        if key not in PROFILES or isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value) or value < 0:
            raise ValueError('invalid decode measurement')
    result = {'mode': 'static', 'candidateProfile': None, 'nativePlaybackCertified': False,
              'productionEligible': False, 'settingsWritten': False, 'gpuRequired': False}
    if (type(available_ram) is not int or available_ram <= 0 or
            type(logical_cpus) is not int or logical_cpus <= 0):
        return {**result, 'reason': 'unknown resource headroom'}
    for profile in PROFILES:
        w, h, fps = profile
        if battery_saver and (w > 1280 or fps > 30):
            continue
        if logical_cpus < 2 and w > 960:
            continue
        if available_ram < MIN_RAM[profile]:
            continue
        # 25% margin above real time before even proposing a playback trial.
        if measurements.get(profile, 0) >= fps * 1.25:
            return {**result, 'mode': 'video-trial', 'candidateProfile': list(profile),
                    'reason': 'synthetic CPU decode headroom; actual asset test still required'}
    return {**result, 'reason': 'no measured eligible profile'}
