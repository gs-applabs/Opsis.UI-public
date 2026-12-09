"""Conservative host headroom and exception-safe Vulkan resource cleanup."""
MIB = 1024**2


def host_reserve(width, height, accounted_bytes=0):
    """Admission policy, not an upper bound or measurement of RAM/VRAM.

    Keep room for CPU-side image copies, transfers and miscellaneous workspace.
    Recheck after batches are prepared; their live RAM is already reflected in
    available RAM. Count the logical GPU plan again conservatively for UMA.
    """
    if (any(type(x) is not int for x in (width, height, accounted_bytes))
            or not 32 <= width <= 3840 or not 32 <= height <= 2160
            or not 0 <= accounted_bytes <= 512*MIB):
        raise ValueError('invalid Vulkan host reserve inputs')
    return 256*MIB + width*height*64 + accounted_bytes*2


def require_host_headroom(width, height, accounted_bytes=0, *, reader=None):
    if reader is None:
        from resource_guard import available_ram
        reader = available_ram
    minimum = host_reserve(width, height, accounted_bytes)
    observed = reader()
    if type(observed) is not int or observed < minimum:
        raise RuntimeError(f'Vulkan blocked: available host RAM {observed!r}, required {minimum} bytes')
    return {'availableHostRAMBytes': observed, 'minimumHostRAMBytes': minimum,
            'peakHostRAMMeasured': False, 'physicalVRAMMeasured': False,
            'includesDriverOverhead': False}


def destroy_resources(resources, device, *, primary=None):
    """Attempt every destroy in reverse order, even after an individual failure.

    Preserve the original render exception (if any), including its traceback.
    A successful render with failed cleanup must not return a success report.
    """
    failures = []
    for resource in (*reversed(resources), *((device,) if device is not None else ())):
        try:
            resource.destroy()
        except Exception as exc:
            failures.append(exc)
    if failures:
        if primary is not None:
            for exc in failures:
                primary.add_note(f'Vulkan cleanup failed: {type(exc).__name__}: {exc}')
        else:
            raise ExceptionGroup('Vulkan resource cleanup failed', failures)
