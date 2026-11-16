"""Describe AEAN's compact K3-style backbone; optionally run a tiny CPU forward pass."""
import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--arch',choices=['kimi_k3_compact','nanbeige4_1','qwen3_5_2b'],default='kimi_k3_compact')
    parser.add_argument('--preset',choices=['tiny','mid','seed','growth','scale'],default='tiny')
    parser.add_argument('--smoke',action='store_true',help='tiny preset only; synthetic CPU inference without training')
    parser.add_argument('--tokens',type=int,default=8)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if args.smoke and args.preset!='tiny':parser.error('CPU smoke is restricted to tiny; other presets are description-only')
    if not 1<=args.tokens<=128:parser.error('--tokens must be 1..128')
    if args.arch in ('nanbeige4_1','qwen3_5_2b'):
        from aean.hf_route import config_for, module_for
        mod=module_for(args.arch)
        cfg=config_for(args.arch)
        result=mod.backbone_spec(cfg)
        result.update(preset=args.arch,
                      weights_status=mod.weights_status(cfg))
        if args.smoke:
            if mod.weights_status(cfg)['status']!='present':
                result.update(mode='weights_missing',
                              smoke_skipped='weights not on disk')
            else:
                import torch
                torch.set_num_threads(1)
                # these are bf16 checkpoints — loading fp32 doubles the
                # resident footprint for no fidelity gain
                model=mod.AEANHFModel(cfg).load_pretrained(
                    torch_dtype=torch.bfloat16).eval()
                ids=torch.arange(args.tokens,dtype=torch.long).unsqueeze(0)%cfg.vocab_size
                start=time.perf_counter()
                with torch.no_grad():outputs=model(ids)
                result=model.backbone_info()
                result.update(mode='pretrained_cpu_forward',
                    weights=f'{cfg.hf_model_id} local snapshot',
                    forward_seconds=time.perf_counter()-start,
                    output_shapes={k:list(v.shape) for k,v in outputs.items() if v is not None},
                    all_outputs_finite=all(torch.isfinite(v).all().item() for v in outputs.values() if v is not None))
        if args.output:
            args.output.parent.mkdir(parents=True,exist_ok=True)
            args.output.write_text(json.dumps(result,indent=2),encoding='utf-8')
        print(json.dumps(result,indent=2))
        return
    from aean import kimi_k3_compact,backbone_spec,AEANModel
    cfg=kimi_k3_compact(args.preset)
    result=backbone_spec(cfg);result.update(preset=args.preset,mode='configuration_only',weights_allocated=False)
    if args.smoke:
        import torch
        torch.set_num_threads(1);torch.manual_seed(317)
        model=AEANModel(cfg).eval()
        ids=torch.arange(args.tokens,dtype=torch.long).unsqueeze(0)%cfg.vocab_size
        state=torch.zeros(1,1,19)
        start=time.perf_counter()
        with torch.no_grad():outputs=model(ids,state=state)
        result=model.backbone_info()
        result.update(preset=args.preset,mode='synthetic_cpu_forward',weights_allocated=True,
            weights='random local initialization',training_steps=0,new_spending=0,
            forward_seconds=time.perf_counter()-start,
            output_shapes={k:list(v.shape) for k,v in outputs.items() if v is not None},
            all_outputs_finite=all(torch.isfinite(v).all().item() for v in outputs.values() if v is not None))
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
