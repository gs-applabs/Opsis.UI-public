"""Conservative logical allocation accounting; not measured VRAM or a GPU stress test."""
from numbers import Integral

MIB=1024**2

def plan(width,height,shadow,batch_bytes,vertex_max,storage_max,texture_max,environment_bytes,rows=0,capacity=8):
    values=(width,height,shadow,batch_bytes,vertex_max,storage_max,texture_max,environment_bytes,rows,capacity)
    if any(type(x) is not int for x in values) or not (32<=width<=3840 and 32<=height<=2160 and 32<=shadow<=2048 and 0<=rows<=min(height,256) and 1<=capacity<=16):raise ValueError('invalid resource dimensions or capacity')
    if not (0<vertex_max<=batch_bytes and 0<storage_max<=batch_bytes and 1<=texture_max<=4096 and 160<=environment_bytes<=MIB and batch_bytes<=256*MIB):raise ValueError('invalid resource payload budget')
    counts=width*rows*4;records=width*rows*capacity*32
    if counts+records>16*MIB:raise ValueError('fragment allocation exceeds 16 MiB')
    targets=width*height*12+shadow*shadow*4
    padded_row=((width*4+255)//256)*256
    readback=padded_row*height
    # Count both target readbacks and the largest complete fragment readback conservatively.
    transfer=2*readback+counts+records
    resident=batch_bytes+environment_bytes+targets+counts+records+(16 if rows else 0)
    accounted=resident+transfer
    if accounted>512*MIB:raise ValueError('logical GPU and readback budget exceeds 512 MiB')
    requirements={
        'max-texture-dimension-2d':max(width,height,shadow,texture_max),
        'max-bind-groups':4, # the material shader always declares @group(3)
        'max-bind-groups-plus-vertex-buffers':5,
        'max-bindings-per-bind-group':18,
        'max-sampled-textures-per-shader-stage':10,
        'max-samplers-per-shader-stage':9,
        'max-storage-buffers-per-shader-stage':2 if rows else 1,
        'max-uniform-buffers-per-shader-stage':3 if rows else 2,
        'max-uniform-buffer-binding-size':160,
        'max-storage-buffer-binding-size':max(storage_max,counts,records),
        'max-buffer-size':max(vertex_max,storage_max,counts,records,readback,160),
        'max-vertex-buffers':1,
        'max-vertex-attributes':16,
        'max-vertex-buffer-array-stride':192,
        'max-inter-stage-shader-components':48,
        'max-inter-stage-shader-variables':16,
        'max-color-attachments':2,
        'max-color-attachment-bytes-per-sample':12,
    }
    return {'residentPayloadBytes':resident,'readbackAllowanceBytes':transfer,'accountedBytes':accounted,'budgetBytes':512*MIB,'fragmentBytes':counts+records,'requirements':requirements,'physicalVRAMMeasured':False,'includesDriverOverhead':False}

def check_limits(requirements,limits):
    """Reject missing limits as well as insufficient capabilities. No fallback."""
    normalized={}
    for key, value in limits.items():
        canonical=str(key).replace('_','-')
        if canonical not in requirements:
            continue
        if isinstance(value,bool) or not isinstance(value,Integral) or value<0:
            raise RuntimeError(f'Invalid Vulkan limit {canonical}: {value!r}')
        if canonical in normalized and normalized[canonical]!=value:
            raise RuntimeError(f'Conflicting Vulkan limit aliases: {canonical}')
        normalized[canonical]=value
    for key,minimum in requirements.items():
        actual=normalized.get(key)
        if isinstance(actual,bool) or not isinstance(actual,Integral) or actual<minimum:
            raise RuntimeError(f'Vulkan limit {key}: required {minimum}, available {actual!r}')
    return True


# wgpu-py 0.19.3 pins wgpu-native 22.1.0.5 (fad19f5990d8eb9a6e942eb957344957193fe66d).
# Its conv.rs explicitly leaves these four C ABI fields unpopulated (TODO).
# Do not invent capabilities: report the unexposed limits and require successful
# native pipeline creation/readback. All independently exposed limits stay strict.
LEGACY_UNEXPOSED = {
    'max-bind-groups-plus-vertex-buffers': 5,
    'max-inter-stage-shader-variables': 16,
    'max-color-attachments': 2,
    'max-color-attachment-bytes-per-sample': 12,
}


def check_native_limits(requirements, limits, *, backend, python_version, native_version):
    """Version-scoped handling of zero placeholders; never applies to unknown runtimes."""
    pending = []
    exposed = dict(requirements)
    pinned = (str(backend).lower() == 'vulkan' and python_version == '0.19.3'
              and tuple(native_version) == (22, 1, 0, 5))
    if pinned:
        for key, ceiling in LEGACY_UNEXPOSED.items():
            if key not in requirements:
                continue
            values = [v for k, v in limits.items() if str(k).replace('_', '-') == key]
            if (values and all(isinstance(v, Integral) and not isinstance(v, bool) and v == 0 for v in values)
                    and type(requirements[key]) is int and 0 < requirements[key] <= ceiling):
                if key == 'max-bind-groups-plus-vertex-buffers':
                    groups = requirements.get('max-bind-groups')
                    vertices = requirements.get('max-vertex-buffers')
                    if (type(groups) is not int or type(vertices) is not int
                            or groups < 1 or vertices < 1 or groups + vertices != requirements[key]):
                        continue
                if key == 'max-inter-stage-shader-variables':
                    components = requirements.get('max-inter-stage-shader-components')
                    if type(components) is not int or not requirements[key] <= components <= 48:
                        continue
                pending.append(key)
                del exposed[key]
    # wgpu-py 0.33.0 targets native 29.0.1.1 at 6aed50955d934ac36049ba8d002034841633ae02.
    # Native conv.rs leaves the combined limit unpopulated; its WGPULimits
    # no longer exposes maxInterStageShaderComponents. Never synthesize values.
    modern = (str(backend).lower() == 'vulkan' and python_version == '0.33.0'
              and tuple(native_version) == (29, 0, 1, 1))
    if modern:
        key = 'max-bind-groups-plus-vertex-buffers'
        values = [v for k, v in limits.items() if str(k).replace('_', '-') == key]
        groups = requirements.get('max-bind-groups')
        vertices = requirements.get('max-vertex-buffers')
        if (key in requirements and values
                and all(isinstance(v, Integral) and not isinstance(v, bool) and v == 0 for v in values)
                and type(groups) is int and groups in (3, 4) and type(vertices) is int and vertices == 1
                and type(requirements[key]) is int and requirements[key] == groups + vertices):
            pending.append(key)
            del exposed[key]
        key = 'max-inter-stage-shader-components'
        values = [v for k, v in limits.items() if str(k).replace('_', '-') == key]
        # Only the absent field in the pinned modern ABI is deferred. If present,
        # including a zero/malformed value, the ordinary strict check applies.
        if (key in requirements and not values and type(requirements[key]) is int
                and 0 < requirements[key] <= 48
                and type(requirements.get('max-inter-stage-shader-variables')) is int
                and 0 < requirements['max-inter-stage-shader-variables'] <= 16):
            pending.append(key)
            del exposed[key]
    check_limits(exposed, limits)
    return {'strictLimitsChecked': len(exposed), 'unexposedLimits': sorted(pending),
            'requiresNativePipelineValidation': bool(pending),
            'unexposedLimitsCertified': False}


# Engine ceilings for a reusable device. Request capability, not allocation.
# A frame still undergoes its own strict logical memory and limit admission.
SESSION_CEILINGS = {
    'max-texture-dimension-2d': 4096,
    'max-bind-groups': 4,
    'max-bind-groups-plus-vertex-buffers': 5,
    'max-bindings-per-bind-group': 25,
    'max-sampled-textures-per-shader-stage': 14,
    'max-samplers-per-shader-stage': 12,
    'max-storage-buffers-per-shader-stage': 2,
    'max-uniform-buffers-per-shader-stage': 3,
    'max-storage-buffer-binding-size': 256*MIB,
    'max-buffer-size': 512*MIB,
}

def requested_limits(requirements, limits, *, reusable=False, **identity):
    """Negotiate exposed limits before device creation, never invent a value.

    wgpu device defaults can be lower than adapter capabilities. A session
    reserves the supported portion of the engine envelope so that subsequent
    frames can use larger admitted resources without silently switching GPUs.
    """
    if type(reusable) is not bool:
        raise ValueError('invalid reusable device flag')
    evidence = check_native_limits(requirements, limits, **identity)
    exposed = {str(k).replace('_', '-'): int(v) for k, v in limits.items()
               if isinstance(v, Integral) and not isinstance(v, bool)}
    result = {}
    for key, minimum in requirements.items():
        if key in evidence['unexposedLimits']:
            continue
        result[key] = max(minimum, min(exposed[key], SESSION_CEILINGS.get(key, minimum))) if reusable else minimum
    return result
