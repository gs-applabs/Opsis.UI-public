"""Production-candidate temporal admission; reuse the existing R134 verifier.

This is screening, never rights clearance, visual approval or installation.
"""
from temporal_verify import analyze, motion_field_period


def require_recipe_period(spec, seconds):
    """Reject a provably shorter motion-only recipe before the expensive encode."""
    period = motion_field_period(spec, seconds)
    if period is not None:
        known = period['wholeRecipeUniqueSeconds']
        if known is not None and known < seconds - 1e-6:
            raise ValueError(f'production recipe repeats after {known:g}s; expected {seconds}s')
    return period


def screen_candidate(media, width, height, fps, seconds, period):
    """Require full-decode temporal evidence before staged publication."""
    report = analyze(media, width, height, fps, seconds)
    if report['technicalVerdict'] != 'PASS' or report['failures'] != []:
        raise ValueError('production temporal screening failed: ' + ', '.join(report['failures']))
    if report['metrics']['uniqueSeconds'] < seconds - 1e-6:
        raise ValueError('production temporal screening found a shorter unique duration')
    return {'temporalScreening': report, 'analyticMotionPeriod': period,
            'approved': False, 'installerEligible': False, 'productionEligible': False,
            'manualVisualReviewRequired': True}
