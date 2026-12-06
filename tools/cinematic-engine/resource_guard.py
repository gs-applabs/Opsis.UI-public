"""Conservative resource preflight. Unknown readings never certify available memory."""
import os, platform
from pathlib import Path
GIB=1024**3

def available_ram():
    if platform.system()=="Windows":
        import ctypes
        class Memory(ctypes.Structure):
            _fields_=[("length",ctypes.c_ulong),("load",ctypes.c_ulong)]+[(k,ctypes.c_ulonglong) for k in ("totalPhys","availPhys","totalPageFile","availPageFile","totalVirtual","availVirtual","availExtendedVirtual")]
        m=Memory();m.length=ctypes.sizeof(m)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return int(m.availPhys)
    elif platform.system()=="Linux":
        try:
            values={k.split(":")[0]:int(k.split(":")[1].strip().split()[0])*1024 for k in Path("/proc/meminfo").read_text().splitlines() if ":" in k}
            free=values["MemAvailable"]
            # The root cgroup v2 limit is useful in ordinary containers, not a complete nested-cgroup discovery.
            limit=Path("/sys/fs/cgroup/memory.max")
            if limit.is_file():
                value=limit.read_text().strip()
                if value!="max":free=min(free,max(0,int(value)-int(Path("/sys/fs/cgroup/memory.current").read_text())))
            return free
        except (OSError,ValueError,KeyError):pass
    return None

def require_ai_headroom(info,model_bytes,width,height,frames,ram=None):
    if ram is None:ram=available_ram()
    if type(model_bytes) is not int or model_bytes<=0:raise ValueError("invalid model size")
    # Conservative admission policy, not a model-specific peak-memory estimate.
    frame_bytes=width*height*frames*3
    minimum_ram=model_bytes+max(2*GIB,frame_bytes*4)
    minimum_vram=4*GIB if width<=256 and height<=256 and frames<=9 else 8*GIB
    free=info.get("freeVRAMBytes")
    if ram is None or ram<minimum_ram:
        raise RuntimeError(f"AI blocked: available RAM unknown or below conservative budget {minimum_ram/GIB:.1f} GiB")
    if free is None or free<minimum_vram:
        raise RuntimeError(f"AI blocked: free VRAM unknown or below conservative budget {minimum_vram/GIB:.1f} GiB")
    return {"availableRAMBytes":ram,"freeVRAMBytes":free,"minimumRAMBytes":minimum_ram,"minimumVRAMBytes":minimum_vram,"modelBytes":model_bytes,"peakMemoryGuaranteed":False}
