"""In-place streaming int8 conversion of the MoonViT-V2 safetensors.

Variant of scripts/moonvit_int8_convert.py for a nearly-full disk:
tensors are processed in DESCENDING source-offset order and the source
file is truncated after each one, so the ~450MB int8 output grows while
the ~895MB bf16 source shrinks -- peak extra disk use is ~one tensor
chunk, not the output size. The source is re-downloadable via
scripts/download_moonvit.py; a crash mid-run leaves both files partial
and requires that re-download. numpy-only (no torch import): bf16 is a
top-half float32, so uint16<<16 bitcasts decode it exactly.

    PYTHONPATH=. python scripts/moonvit_int8_inplace.py
"""

import argparse
import json
import os
import struct
import sys

sys.path.insert(0, __file__.rsplit('scripts', 1)[0].rstrip('/\\'))

_DT = {'BF16': 2, 'F16': 2, 'F32': 4, 'I8': 1}


def _norm(k):
    return (k.replace('vision_tower.', '')
             .replace('mm_projector.', '')
             .replace('encoder.', ''))


def _parse_header(path):
    with open(path, 'rb') as f:
        (hlen,) = struct.unpack('<Q', f.read(8))
        header = json.loads(f.read(hlen))
    base = 8 + hlen
    meta = header.get('__metadata__')
    entries = []
    for k, e in header.items():
        if k == '__metadata__':
            continue
        s, t = e['data_offsets']
        entries.append({'key': k, 'dtype': e['dtype'], 'shape': e['shape'],
                        'off': base + s, 'end': base + t,
                        'numel': int(__import__('math').prod(e['shape']))})
    return base, meta, entries


def _bf16_chunk(fh, off, shape, r0, r1, cols):
    import numpy as np
    fh.seek(off + r0 * cols * 2)
    raw = np.frombuffer(fh.read((r1 - r0) * cols * 2), dtype=np.uint16)
    f32 = (raw.astype(np.uint32) << 16).view(np.float32)
    return f32.reshape(r1 - r0, cols)


def convert(src, dst, min_numel=1_000_000, row_chunk=256):
    import numpy as np
    base, meta, entries = _parse_header(src)
    entries.sort(key=lambda e: -e['off'])          # tail-first
    subs = []
    for e in entries:
        k2, shape = _norm(e['key']), e['shape']
        if e['dtype'] == 'BF16' and k2.endswith('.weight') \
                and len(shape) == 2 and e['numel'] >= min_numel:
            subs.append((e, [(k2 + '.int8', 'I8', shape, 'q'),
                             (k2 + '.scale', 'F16', [shape[0]], 'scale')]))
        else:
            subs.append((e, [(k2, e['dtype'], shape, 'raw')]))
    header = {}
    off = 0
    for e, s in subs:
        for key, dt, shape, kind in s:
            nb = int(np.prod(shape)) * _DT[dt]
            header[key] = {'dtype': dt, 'shape': shape,
                           'data_offsets': [off, off + nb]}
            off += nb
    if meta:
        header['__metadata__'] = meta
    hj = json.dumps(header).encode()
    tmp = dst + '.partial'
    if os.path.exists(tmp):
        raise SystemExit(f'{tmp} exists -- remove stale partial output first')
    rows_done = converted = raw_copied = 0
    with open(src, 'r+b') as fin, open(tmp, 'wb') as out:
        out.write(struct.pack('<Q', len(hj)))
        out.write(hj)
        for e, s in subs:
            for key, dt, shape, kind in s:
                if kind == 'raw':
                    fin.seek(e['off'])
                    remaining = e['end'] - e['off']
                    while remaining:
                        chunk = fin.read(min(1 << 20, remaining))
                        if not chunk:
                            break
                        out.write(chunk)
                        remaining -= len(chunk)
                    raw_copied += 1
                elif kind == 'scale':
                    rows = shape[0]
                    scale = np.empty(rows, dtype=np.float32)
                    for r0 in range(0, rows, row_chunk):
                        r1 = min(rows, r0 + row_chunk)
                        scale[r0:r1] = np.clip(
                            np.abs(_bf16_chunk(
                                fin, e['off'], shape, r0, r1, e['shape'][1])
                            ).max(1), 1e-8, None) / 127.0
                    out.write(scale.astype(np.float16).tobytes())
                else:  # 'q'
                    rows, cols = shape
                    for r0 in range(0, rows, row_chunk):
                        r1 = min(rows, r0 + row_chunk)
                        w = _bf16_chunk(fin, e['off'], shape, r0, r1, cols)
                        scale = np.clip(np.abs(w).max(1), 1e-8, None) / 127.0
                        q = np.clip(np.round(w / scale[:, None]),
                                    -127, 127).astype(np.int8)
                        out.write(q.tobytes())
                        rows_done += r1 - r0
                    converted += 1
            fin.truncate(e['off'])               # shrink consumed tail
        fin.truncate(0)
    os.replace(tmp, dst)
    os.remove(src)
    print(json.dumps({'dst': dst, 'quantized_tensors': converted,
                      'raw_tensors': raw_copied,
                      'src_removed': not os.path.exists(src)}))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--src', default='data/moonvit_v2.safetensors')
    ap.add_argument('--dst', default='data/moonvit_v2_int8.safetensors')
    a = ap.parse_args()
    convert(a.src, a.dst)
