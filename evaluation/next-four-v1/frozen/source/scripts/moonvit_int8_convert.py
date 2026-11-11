"""Streaming weight-only int8 conversion of the MoonViT-V2 safetensors.

Writes the output safetensors file incrementally -- header, then one
tensor at a time in row chunks -- so peak extra RAM is a few MB, not
the ~450MB output. Needed on co-tenanted boxes where free RAM < file.

    PYTHONPATH=. python scripts/moonvit_int8_convert.py

Keys normalized like load_moonvit() strips prefixes, so
load_moonvit_int8() can fill the skeleton directly.
"""

import argparse
import json
import struct
import sys

sys.path.insert(0, __file__.rsplit('scripts', 1)[0].rstrip('/\\'))

_DT = {'torch.bfloat16': 'BF16', 'torch.float16': 'F16',
       'torch.float32': 'F32', 'torch.int8': 'I8'}
_SZ = {'BF16': 2, 'F16': 2, 'F32': 4, 'I8': 1}


def _norm(k):
    return (k.replace('vision_tower.', '')
             .replace('mm_projector.', '')
             .replace('encoder.', ''))


def _bf16_bytes(t):
    """bf16 -> bytes; numpy has no bf16, bitcast via int16."""
    return t.view(__import__('torch').int16).numpy().tobytes()


def convert(src, dst, min_numel=1_000_000, row_chunk=256):
    from safetensors import safe_open
    import torch
    # pass 1: headers + offsets only (shapes are lazy, no data read)
    entries = []   # (key, dtype, shape, nbytes)
    off = 0
    with safe_open(src, 'pt') as f:
        for k in f.keys():
            k2, sl = _norm(k), f.get_slice(k)
            shape, dt = sl.get_shape(), str(sl.get_dtype())
            numel = 1
            for d in shape:
                numel *= d
            if k2.endswith('.weight') and len(shape) == 2 \
                    and numel >= min_numel:
                entries.append((k2 + '.int8', 'I8', list(shape), numel,
                                k, 'q'))
                entries.append((k2 + '.scale', 'F16', [shape[0]],
                                shape[0] * 2, k, 'scale'))
            else:
                dt = dt if dt in _SZ else _DT[dt]
                entries.append((k2, dt, list(shape),
                                numel * _SZ[dt], k, 'raw'))
    header = {}
    for key, dt, shape, nb, _, _ in entries:
        header[key] = {'dtype': dt, 'shape': shape,
                       'data_offsets': [off, off + nb]}
        off += nb
    hj = json.dumps(header).encode()
    # pass 2: write header then each tensor's bytes
    by_src = {}
    for i, (key, dt, shape, nb, k, kind) in enumerate(entries):
        by_src.setdefault(k, []).append((key, dt, shape, kind))
    check = None
    with safe_open(src, 'pt') as f, open(dst, 'wb') as out:
        out.write(struct.pack('<Q', len(hj)))
        out.write(hj)
        for k, subs in by_src.items():
            t = f.get_tensor(k)
            needs_scale = any(kind in ('q', 'scale')
                              for _, _, _, kind in subs)
            scale = None
            if needs_scale:
                # per-row max in chunks -- never a full fp32 copy
                scale = torch.empty(t.shape[0])
                for r0 in range(0, t.shape[0], row_chunk):
                    scale[r0:r0 + row_chunk] = (
                        t[r0:r0 + row_chunk].float().abs()
                        .amax(1).clamp_min(1e-8) / 127.0)
            for key, dt, shape, kind in subs:
                if kind == 'raw':
                    out.write(_bf16_bytes(t)
                              if 'bfloat16' in str(t.dtype)
                              else t.numpy().tobytes())
                elif kind == 'scale':
                    out.write(scale.half().view(torch.int16)
                              .numpy().tobytes())
                    check = (key, t.shape[0])
                else:  # 'q' -- int8 rows in chunks
                    for r0 in range(0, shape[0], row_chunk):
                        wc = t[r0:r0 + row_chunk].float()
                        out.write((wc / scale[r0:r0 + row_chunk]
                                   .unsqueeze(1)).round()
                                  .clamp(-127, 127).to(torch.int8)
                                  .numpy().tobytes())
            del t
    if check:
        print(f'converted -> {dst}; sample scale rows {check[1]}')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default='data/moonvit_v2.safetensors')
    ap.add_argument('--dst', default='data/moonvit_v2_int8.safetensors')
    a = ap.parse_args()
    convert(a.src, a.dst)
