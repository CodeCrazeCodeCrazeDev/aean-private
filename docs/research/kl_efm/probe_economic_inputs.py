"""Reproduce structured-input boundary findings against the existing Kimi route."""

import json

import torch

from aean.config import kimi_k3_compact
from aean.model import build_model


def main():
    torch.set_num_threads(1)
    torch.manual_seed(71)
    model = build_model(kimi_k3_compact("tiny")).eval()
    tokens = torch.tensor([[1, 2, 3, 4]])
    state = torch.linspace(0, 1, 20).view(1, 1, 20)
    swapped = state.clone()
    swapped[..., 18:20] = state[..., 18:20].flip(-1)
    bad = state[..., :19].clone()
    bad[..., 0] = float("nan")
    with torch.inference_mode():
        shapes = {width: list(model(tokens, state=state[..., :width])["action_logits"].shape)
                  for width in (18, 19, 20)}
        original = model(tokens, state=state)["action_logits"]
        altered = model(tokens, state=swapped)["action_logits"]
        output = model(tokens, state=bad)
        cache = model.new_cache(1)
        model(tokens, state=state[..., :19], cache=cache, use_cache=True)
        try:
            model(tokens[:, -1:], state=state[..., :19], cache=cache, use_cache=True)
        except ValueError as exc:
            rejection = str(exc)
        else:
            rejection = None
    print(json.dumps({
        "seed": 71,
        "torch": torch.__version__,
        "accepted_widths_and_action_shapes": shapes,
        "swapped_overflow_fields_max_action_logit_delta": (original - altered).abs().max().item(),
        "nonfinite_outputs": [key for key, value in output.items()
                              if value is not None and not value.isfinite().all()],
        "economic_prefill_cache_position": cache.pos,
        "repeated_state_rejection": rejection,
    }, indent=2))


if __name__ == "__main__":
    main()
