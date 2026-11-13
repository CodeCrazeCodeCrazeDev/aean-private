"""In-place int8 converter tests: safetensors fixture -> convert ->
re-parse. Covers quantization math, raw passthrough, source removal,
and the stale-partial guard. numpy-only, no torch, no real weights."""
import json
import os
import struct
import unittest

import numpy as np

from scripts.moonvit_int8_inplace import _DT, _norm, _parse_header, \
    convert


def _bf16(arr):
    return (arr.astype(np.float32).view(np.uint32) >> 16).astype(
        np.uint16)


def _bf16_decode(u16):
    return (u16.astype(np.uint32) << 16).view(np.float32)


def _write_st(path, tensors):
    header, off = {}, 0
    for k, (dt, shape, data) in tensors.items():
        header[k] = {'dtype': dt, 'shape': shape,
                     'data_offsets': [off, off + len(data)]}
        off += len(data)
    hj = json.dumps(header).encode()
    with open(path, 'wb') as f:
        f.write(struct.pack('<Q', len(hj)))
        f.write(hj)
        for _, _, data in tensors.values():
            f.write(data)


def _read_tensor(path, key):
    base, meta, entries = _parse_header(path)
    e = next(e for e in entries if e['key'] == key)
    with open(path, 'rb') as f:
        f.seek(e['off'])
        return e, f.read(e['end'] - e['off'])


class TestInplaceInt8(unittest.TestCase):

    def _fixture(self, tmp):
        rng = np.random.default_rng(0)
        w = rng.normal(0, 0.05, (64, 32)).astype(np.float32)
        raw = rng.normal(0, 1, 40).astype(np.float32)
        src = os.path.join(tmp, 'm.safetensors')
        _write_st(src, {
            'vision_tower.blocks.0.mlp.weight': (
                'BF16', [64, 32], _bf16(w).tobytes()),
            'blocks.0.norm.bias': (
                'F32', [40], raw.tobytes()),
        })
        return src, w, raw

    def test_quantize_passthrough_source_removed(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            src, w, raw = self._fixture(tmp)
            dst = os.path.join(tmp, 'm_i8.safetensors')
            convert(src, dst, min_numel=8, row_chunk=16)

            self.assertFalse(os.path.exists(src))
            self.assertFalse(os.path.exists(dst + '.partial'))
            _, _, entries = _parse_header(dst)
            keys = {e['key'] for e in entries}
            self.assertIn('blocks.0.mlp.weight.int8', keys)
            self.assertIn('blocks.0.mlp.weight.scale', keys)

            e, data = _read_tensor(dst, 'blocks.0.mlp.weight.int8')
            self.assertEqual(e['dtype'], 'I8')
            q = np.frombuffer(data, np.int8).reshape(64, 32)
            e, data = _read_tensor(dst, 'blocks.0.mlp.weight.scale')
            self.assertEqual(e['dtype'], 'F16')
            s = np.frombuffer(data, np.float16).astype(np.float32)
            ref = _bf16_decode(_bf16(w))          # stored values
            deq = q.astype(np.float32) * s[:, None]
            self.assertLessEqual(np.abs(deq - ref).max(),
                                 s.max() * 1.5)

            e, data = _read_tensor(dst, 'blocks.0.norm.bias')
            self.assertEqual(e['dtype'], 'F32')
            self.assertEqual(data, raw.tobytes())

    def test_stale_partial_refused(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            src, _, _ = self._fixture(tmp)
            dst = os.path.join(tmp, 'm_i8.safetensors')
            open(dst + '.partial', 'w').write('stale')
            with self.assertRaises(SystemExit):
                convert(src, dst, min_numel=8)
            self.assertTrue(os.path.exists(src))  # untouched

    def test_small_tensor_not_quantized(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            src, w, _ = self._fixture(tmp)
            dst = os.path.join(tmp, 'm_i8.safetensors')
            convert(src, dst, min_numel=10 ** 9)   # nothing qualifies
            _, _, entries = _parse_header(dst)
            keys = {e['key'] for e in entries}
            self.assertIn('blocks.0.mlp.weight', keys)
            self.assertNotIn('blocks.0.mlp.weight.int8', keys)


if __name__ == '__main__':
    unittest.main()
