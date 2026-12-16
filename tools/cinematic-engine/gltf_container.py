"""Bounded GLB 2.0 container reader; external buffers remain unsupported."""
import json
import struct
from pathlib import Path

MAX_GLB_BYTES = 256 * 1024**2
MAX_JSON_BYTES = 16 * 1024**2


def _unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError('duplicate GLB JSON key')
        obj[key] = value
    return obj


def _bad_constant(value):
    raise ValueError('nonfinite GLB JSON constant')


def parse_glb(path):
    path = Path(path)
    with path.open('rb') as stream:
        header = stream.read(12)
        if len(header) != 12:
            raise ValueError('truncated GLB header')
        magic, version, size = struct.unpack('<4sII', header)
        if magic != b'glTF' or version != 2 or not 20 <= size <= MAX_GLB_BYTES:
            raise ValueError('invalid GLB2 header or size budget')
        remaining = size - 12
        doc = None
        binary = None
        while remaining:
            if remaining < 8:
                raise ValueError('truncated GLB chunk header')
            header = stream.read(8)
            if len(header) != 8:
                raise ValueError('truncated GLB chunk header')
            length, kind = struct.unpack('<I4s', header)
            remaining -= 8
            if length % 4 or length > remaining:
                raise ValueError('invalid GLB chunk size')
            if doc is None and kind != b'JSON':
                raise ValueError('GLB JSON must be first')
            if kind == b'JSON':
                if doc is not None or not 0 < length <= MAX_JSON_BYTES:
                    raise ValueError('duplicate or oversized GLB JSON')
                raw = stream.read(length)
                if len(raw) != length:
                    raise ValueError('truncated GLB JSON')
                try:
                    doc = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_object, parse_constant=_bad_constant)
                except (UnicodeError, RecursionError) as exc:
                    raise ValueError('invalid GLB JSON') from exc
                if not isinstance(doc, dict):
                    raise ValueError('invalid GLB JSON object')
            elif kind == b'BIN\0':
                if binary is not None:
                    raise ValueError('duplicate GLB BIN')
                binary = stream.read(length)
                if len(binary) != length:
                    raise ValueError('truncated GLB BIN')
            else:
                # Unknown extension chunks are ignored without allocating their payload.
                stream.seek(length, 1)
            remaining -= length
        if stream.tell() != size or stream.read(1):
            raise ValueError('GLB file length mismatch')
        # A seek over a truncated final unknown chunk can reach past EOF.
        if stream.seek(0, 2) != size:
            raise ValueError('GLB file length mismatch')
    if doc is None:
        raise ValueError('missing GLB JSON')
    buffers = doc.get('buffers', [])
    if not isinstance(buffers, list) or len(buffers) > 1 or any(not isinstance(b, dict) or 'uri' in b for b in buffers):
        raise ValueError('external/multiple buffers unsupported')
    binary = binary if binary is not None else b''
    if buffers:
        declared = buffers[0].get('byteLength')
        if type(declared) is not int or declared < 0 or not declared <= len(binary) <= declared + 3 or any(binary[declared:]):
            raise ValueError('GLB BIN length or padding mismatch')
        binary = binary[:declared]
    elif binary:
        raise ValueError('GLB BIN without declared buffer')
    return doc, binary
