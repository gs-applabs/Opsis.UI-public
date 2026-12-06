"""Bounded structural checks for byte-aligned Safetensors; no tensor execution."""
import json
from pathlib import Path
import struct

# Explicit conservative allowlist. Packed/sub-byte and unknown types need separate review.
BYTE_WIDTH = {"BOOL":1,"U8":1,"I8":1,"U16":2,"I16":2,"U32":4,"I32":4,
              "U64":8,"I64":8,"F16":2,"BF16":2,"F32":4,"F64":8,
              "F8_E4M3":1,"F8_E5M2":1}
MAX_HEADER = 100_000_000


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate safetensors JSON key')
        result[key] = value
    return result


def inspect_safetensors(path):
    p = Path(path)
    if p.is_symlink() or not p.is_file():
        raise ValueError('regular safetensors file required')
    with p.open('rb') as f:
        size = f.seek(0, 2)
        f.seek(0)
        raw = f.read(8)
        if len(raw) != 8:
            raise ValueError('truncated safetensors prefix')
        n = struct.unpack('<Q', raw)[0]
        if not 2 <= n <= min(size-8, MAX_HEADER):
            raise ValueError('invalid safetensors header length')
        raw = f.read(n)
        if len(raw) != n or not raw.startswith(b'{'):
            raise ValueError('invalid safetensors header')
        try:
            header = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_object)
        except (UnicodeError, RecursionError) as e:
            raise ValueError('invalid safetensors JSON') from e
    if not isinstance(header, dict):
        raise ValueError('invalid safetensors header')
    spans = []
    data_bytes = size-8-n
    for name,item in header.items():
        if name == '__metadata__':
            if not isinstance(item,dict) or not all(isinstance(k,str) and isinstance(v,str) for k,v in item.items()):
                raise ValueError('invalid tensor metadata')
            continue
        if not name or not isinstance(item,dict) or set(item) != {'dtype','shape','data_offsets'}:
            raise ValueError('invalid tensor entry')
        dtype,shape,offsets = item['dtype'],item['shape'],item['data_offsets']
        if not isinstance(dtype,str) or dtype not in BYTE_WIDTH:
            raise ValueError('unsupported tensor dtype')
        if not isinstance(shape,list) or len(shape)>64 or any(type(x) is not int or not 0<=x<=2**63-1 for x in shape):
            raise ValueError('invalid tensor shape')
        if not isinstance(offsets,list) or len(offsets)!=2 or any(type(x) is not int for x in offsets):
            raise ValueError('invalid tensor offsets')
        a,b = offsets
        if not 0<=a<=b<=data_bytes:
            raise ValueError('tensor offsets outside data')
        expected = 0 if 0 in shape else BYTE_WIDTH[dtype]
        if expected:
            for dim in shape:
                if expected > (b-a)//dim:
                    raise ValueError('tensor byte length disagrees with shape/dtype')
                expected *= dim
        if expected != b-a:
            raise ValueError('tensor byte length disagrees with shape/dtype')
        spans.append((a,b))
    if not spans:
        raise ValueError('empty tensor inventory')
    end = 0
    for a,b in sorted(spans):
        if a != end:
            raise ValueError('tensor data overlap or gap')
        end = b
    if end != data_bytes:
        raise ValueError('unreferenced tensor data')
    return {'tensorCount':len(spans),'fileBytes':size}
