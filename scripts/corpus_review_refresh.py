"""corpus_review_refresh — operator-run re-attestation for a stale corpus review.

The corpus gate (training/corpus_gate.py) binds training text to a manifest
whose `files[].sha256` must match current bytes and whose `review` block must
match digest(manifest minus review). When an admitted file legitimately
changes, the whole review goes stale and the operator must re-review the
file content and re-attest.

This script does NOT review anything — that judgment is the operator's.
It only performs the bookkeeping so the attestation lands correctly:

  default            : report per-file MATCH/STALE vs the recorded review.
  --attest "source"  : after the operator has reviewed the listed files,
                       update sha256 for changed files, set reviewed_at=now,
                       extend review.valid_until by --months (default 6),
                       record the --attest text as review.source, recompute
                       review.payload_sha256, write the manifest atomically,
                       then re-validate through load_reviewed_corpus so a bad
                       refresh can never leave a half-valid manifest.

Usage:
  PYTHONPATH=. python -B scripts/corpus_review_refresh.py
      --manifest data/lm_docs.review.json
  PYTHONPATH=. python -B scripts/corpus_review_refresh.py
      --manifest data/lm_docs.review.json
      --attest "operator re-review <date>: <what was checked>"
"""
import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.path.insert(0, '.')

from training.corpus_gate import digest, load_reviewed_corpus  # noqa: E402


def _status(manifest_path: Path, manifest: dict) -> list:
    base = manifest_path.parent.resolve()
    rows = []
    for entry in manifest.get('files', []):
        path = (base / entry.get('path', '')).resolve()
        current = hashlib.sha256(path.read_bytes()).hexdigest() \
            if path.exists() else None
        rows.append({
            'id': entry.get('id'),
            'path': entry.get('path'),
            'recorded': entry.get('sha256'),
            'current': current,
            'status': 'MATCH' if current == entry.get('sha256')
                      else ('MISSING' if current is None else 'STALE'),
        })
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--manifest', required=True)
    ap.add_argument('--attest', default=None,
                    help='operator review statement recorded as review.source')
    ap.add_argument('--months', type=int, default=6,
                    help='extend review.valid_until by this many months')
    args = ap.parse_args()

    manifest_path = Path(args.manifest).resolve()
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    rows = _status(manifest_path, manifest)

    print(f'manifest: {manifest_path}')
    print(f'review: by={manifest.get("review", {}).get("by")} '
          f'reviewed_at={manifest.get("review", {}).get("reviewed_at")} '
          f'valid_until={manifest.get("review", {}).get("valid_until")}')
    stale = 0
    for r in rows:
        mark = '' if r['status'] == 'MATCH' else '  <-- needs re-review'
        if r['status'] != 'MATCH':
            stale += 1
        print(f"  {r['id']:<12} {r['status']:<7} "
              f"recorded {str(r['recorded'])[:12]}  "
              f"current {str(r['current'])[:12]}{mark}")

    if stale == 0 and args.attest is None:
        print('all recorded hashes match — nothing to refresh')
        return 0

    if args.attest is None:
        print(f'\n{stale} file(s) changed since review. Read the changed '
              'file(s), then re-attest with:')
        print(f'  --attest "operator re-review {datetime.now(timezone.utc):%Y-%m-%d}: '
              '<what you checked>"')
        return 1

    if stale == 0:
        print('nothing stale — attestation would record no change; refusing')
        return 1
    if not args.attest.strip():
        print('--attest requires a non-empty review statement')
        return 1

    now = datetime.now(timezone.utc)
    by_id = {r['id']: r for r in rows}
    for entry in manifest['files']:
        r = by_id.get(entry.get('id'))
        if r and r['status'] == 'STALE':
            entry['sha256'] = r['current']
            entry['retrieved_at'] = now.isoformat()

    review = manifest.get('review') or {}
    review['by'] = 'operator'
    review['approved'] = True
    review['reviewed_at'] = now.isoformat()
    review['valid_until'] = (now + timedelta(days=31 * args.months)).isoformat()
    review['source'] = args.attest.strip()
    manifest['review'] = review
    review['payload_sha256'] = digest(
        {k: v for k, v in manifest.items() if k != 'review'})

    tmp = manifest_path.with_suffix(manifest_path.suffix + '.tmp')
    tmp.write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + '\n',
                   encoding='utf-8')
    os.replace(tmp, manifest_path)
    print(f'wrote refreshed review: {manifest_path}')

    texts, receipt = load_reviewed_corpus(str(manifest_path),
                                        purpose='language')
    print(f'gate re-validation: {len(texts)} admitted file(s), '
          f'review_sha256={receipt["review_sha256"][:16]}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
