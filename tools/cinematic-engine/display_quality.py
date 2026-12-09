"""Pure display quality policy; does not render, approve, or modify media."""

PRODUCTION_SIZES = ((1920, 1080), (3840, 2160))


def _size(value):
    if not isinstance(value, (tuple, list)) or len(value) != 2 or any(type(n) is not int or n <= 0 or n > 32768 for n in value):
        raise ValueError('invalid pixel dimensions')
    return tuple(value)


def playback_plan(display, available, low_power=False):
    """Select an available production size and aspect-preserving display rectangle.

    Caller must supply only variants already admitted by the release gate.
    No new render, upscale, transcode, or asset approval is implied.
    """
    dw, dh = _size(display)
    if type(low_power) is not bool:
        raise ValueError('invalid low power flag')
    sizes = sorted(set(_size(s) for s in available))
    if not sizes or any(s not in PRODUCTION_SIZES for s in sizes):
        raise ValueError('no valid production variants')
    # Match the visible 16:9 rectangle rather than the entire ultrawide area.
    if dw * 9 <= dh * 16:
        target = (dw, max(1, dw * 9 // 16))
    else:
        target = (max(1, dh * 16 // 9), dh)
    if low_power:
        source = sizes[0]
    else:
        source = next((s for s in sizes if s[0] >= target[0] and s[1] >= target[1]), sizes[-1])
    return {'sourceSize': source, 'displaySize': (dw, dh), 'viewportSize': target,
            'upscaleNeeded': target[0] > source[0] or target[1] > source[1],
            'fit': 'contain', 'lowPower': low_power}
