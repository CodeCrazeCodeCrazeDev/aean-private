"""Describe AEAN's loop-transformer architecture; optionally run a tiny CPU forward pass."""
import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preset', choices=['tiny', '10b'], default='tiny')
    parser.add_argument('--smoke', action='store_true',
                        help='tiny preset only; synthetic CPU inference without training')
    parser.add_argument('--tokens', type=int, default=8)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.smoke and args.preset != 'tiny':
        parser.error('CPU smoke is restricted to tiny; the 10b preset is description-only')
    if not 1 <= args.tokens <= 128:
        parser.error('--tokens must be 1..128')
    from aean.loop_transformer import loop_tf_tiny, loop_tf_10b, loop_tf_spec
    cfg = loop_tf_tiny() if args.preset == 'tiny' else loop_tf_10b()
    result = loop_tf_spec(cfg)
    result.update(preset=args.preset, mode='configuration_only',
                  weights_allocated=False)
    if args.smoke:
        import torch
        torch.set_num_threads(1)
        torch.manual_seed(417)
        from aean.loop_transformer import LoopTransformer
        model = LoopTransformer(cfg).eval()
        ids = torch.arange(args.tokens, dtype=torch.long).unsqueeze(0) % cfg.vocab_size
        start = time.perf_counter()
        with torch.no_grad():
            logits, detail = model(ids, return_detail=True)
        result.update(mode='random_init_cpu_forward',
                      weights='randomly initialized local reference',
                      forward_seconds=time.perf_counter() - start,
                      logits_shape=list(logits.shape),
                      layer_passes=detail['layer_passes'],
                      indexer_calls=detail['indexer_calls'],
                      beta1_mean=detail['beta1'].mean().item(),
                      beta2_mean=detail['beta2'].mean().item(),
                      parameters=sum(p.numel() for p in model.parameters()),
                      all_finite=bool(torch.isfinite(logits).all().item()))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
