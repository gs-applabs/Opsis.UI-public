"""Explicit PyTorch device selection for offline AI; no silent GPU fallback."""


def select_gpu(names, index=None, expected_name=None):
    if not isinstance(names, (list, tuple)) or not 1 <= len(names) <= 64:
        raise ValueError('invalid or empty GPU inventory')
    if any(not isinstance(n, str) or not n.strip() for n in names):
        raise ValueError('invalid GPU name')
    if index is not None and (type(index) is not int or not 0 <= index < len(names)):
        raise ValueError('GPU index out of range')
    if expected_name is not None and (not isinstance(expected_name, str) or not expected_name.strip()):
        raise ValueError('invalid expected GPU name')
    if expected_name is None:
        if len(names) != 1:
            raise ValueError('multiple GPUs: explicit expected GPU name required')
        return 0
    matches = [i for i, name in enumerate(names) if name.strip().casefold() == expected_name.strip().casefold()]
    if index is None:
        if len(matches) != 1:
            raise ValueError('expected GPU name missing or ambiguous; supply matching index')
        return matches[0]
    if index not in matches:
        raise ValueError('GPU index and expected name mismatch')
    return index


def probe_torch_device(torch, index=None, expected_name=None):
    available = bool(torch.cuda.is_available())
    info = {'cuda': available, 'gpuAvailable': False, 'gpuBackend': 'none',
            'hipVersion': getattr(torch.version, 'hip', None),
            'cudaVersion': getattr(torch.version, 'cuda', None)}
    if not available:
        return info
    info['gpuBackend'] = 'rocm' if info['hipVersion'] else ('cuda' if info['cudaVersion'] else 'unknown')
    count = torch.cuda.device_count()
    if type(count) is not int or not 1 <= count <= 64:
        raise ValueError('invalid GPU count')
    names = [torch.cuda.get_device_name(i) for i in range(count)]
    info.update(gpuCount=count, gpuDevices=[{'index': i, 'name': name} for i, name in enumerate(names)])
    try:
        selected = select_gpu(names, index, expected_name)
    except ValueError as exc:
        info['torchError'] = str(exc)
        return info
    info.update(gpuIndex=selected, gpuName=names[selected], vramBytes=int(torch.cuda.get_device_properties(selected).total_memory))
    # bf16 support depends on the currently selected device, not GPU 0.
    with torch.cuda.device(selected):
        info['bf16'] = bool(torch.cuda.is_bf16_supported())
    try:
        free, total = torch.cuda.mem_get_info(selected)
        info['freeVRAMBytes'] = int(free)
    except (RuntimeError, AttributeError):
        info['freeVRAMBytes'] = None
    info['gpuAvailable'] = True
    return info
