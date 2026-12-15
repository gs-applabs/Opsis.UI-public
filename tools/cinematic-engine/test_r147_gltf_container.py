import json
import struct
import tempfile
import unittest
from pathlib import Path
from gltf_container import parse_glb, MAX_GLB_BYTES


def chunk(kind, raw):
    raw += (b' ' if kind == b'JSON' else b'\0') * (-len(raw) % 4)
    return struct.pack('<I4s', len(raw), kind) + raw


def document(size=3):
    return chunk(b'JSON', json.dumps({'asset': {'version': '2.0'}, 'buffers': [{'byteLength': size}]}).encode())


def glb(*chunks):
    body = b''.join(chunks)
    return struct.pack('<4sII', b'glTF', 2, 12 + len(body)) + body


class ContainerTests(unittest.TestCase):
    def parse(self, raw):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'fixture.glb'
            p.write_bytes(raw)
            return parse_glb(p)

    def test_padding_and_unknown_chunk(self):
        doc, binary = self.parse(glb(document(), chunk(b'BIN\0', b'abc'), chunk(b'EXT0', b'abcd')))
        self.assertEqual(doc['buffers'][0]['byteLength'], 3)
        self.assertEqual(binary, b'abc')

    def test_json_only(self):
        doc, binary = self.parse(glb(chunk(b'JSON', b'{"asset":{"version":"2.0"}}')))
        self.assertEqual(binary, b'')

    def test_duplicate_chunks_and_json_keys(self):
        for raw in (glb(document(), document()), glb(document(), chunk(b'BIN\0', b'abc'), chunk(b'BIN\0', b'abc')), glb(chunk(b'JSON', b'{"x":1,"x":2}'))):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                self.parse(raw)

    def test_truncation_and_trailing(self):
        raw = glb(document(), chunk(b'BIN\0', b'abc'), chunk(b'EXT0', b'abcd'))
        for value in (raw[:10], raw[:-1], raw + b'X', raw[:18]):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.parse(value)

    def test_bad_bin_length_padding(self):
        for raw in (glb(document(5), chunk(b'BIN\0', b'abc')), glb(document(), chunk(b'BIN\0', b'abcd')), glb(document(0), chunk(b'BIN\0', b'abcdefgh'))):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                self.parse(raw)

    def test_json_first_and_external(self):
        for raw in (glb(chunk(b'BIN\0', b'abc'), document()), glb(chunk(b'JSON', b'{"buffers":[{"uri":"a.bin","byteLength":3}]}')), glb(chunk(b'JSON', b'{"x":NaN}'))):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                self.parse(raw)

    def test_size_cap(self):
        with self.assertRaises(ValueError):
            self.parse(struct.pack('<4sII', b'glTF', 2, MAX_GLB_BYTES + 1))

if __name__ == '__main__':
    unittest.main()
