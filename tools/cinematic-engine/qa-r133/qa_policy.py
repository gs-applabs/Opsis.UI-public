"""Single source for the QA admission guards and blocked-reason wording. Standard library only.

The guards are the R133 values. A shortfall is reported, never worked around.
"""
GIB = 1024**3
WAN_MIN_AVAILABLE_RAM = 20 * GIB
WAN_MIN_FREE_VRAM = 8 * GIB
WAN_MIN_FREE_DISK = 40 * GIB
FIXTURE_MIN_AVAILABLE_RAM = {1920: 3 * GIB, 3840: 6 * GIB}
FIXTURE_MIN_FREE_DISK = 3 * GIB

def shortfall(code, label, have, need):
    """None when the guard is met; an unknown reading never meets a guard."""
    if have is None:
        return f"{code}_UNKNOWN: {label} unknown; guard {need / GIB:.0f} GiB"
    if have >= need:
        return None
    return f"{code}_BELOW_GUARD: {label} {have / GIB:.2f} GiB, guard {need / GIB:.0f} GiB, short {(need - have) / GIB:.2f} GiB"

def wan_host_reasons(available_ram, free_disk, snapshot_present):
    found = [shortfall("RAM", "available RAM", available_ram, WAN_MIN_AVAILABLE_RAM)]
    if not snapshot_present:
        found.append(shortfall("DISK", "free disk", free_disk, WAN_MIN_FREE_DISK))
    return [x for x in found if x]

def fixture_reasons(width, available_ram, free_disk):
    found = [shortfall("RAM", "available RAM", available_ram, FIXTURE_MIN_AVAILABLE_RAM[width]),
             shortfall("DISK", "free disk", free_disk, FIXTURE_MIN_FREE_DISK)]
    return [x for x in found if x]

def blocked_reason(text):
    """Last 'BLOCKED:' line a worker printed, bounded for the summary."""
    lines = [x.split("BLOCKED:", 1)[1].strip() for x in text.splitlines() if x.lstrip().startswith("BLOCKED:")]
    return lines[-1][:600] if lines else None
