"""Quantization-aware path: 4-bit fake-quant on Linear weights
(MXFP4-ish: per-output-channel absmax scaling). Weights stay in master
precision; the forward pass sees the quantized values so training learns
around the quantization error.
"""

import torch
import torch.nn as nn


def fake_quant_4bit(w: torch.Tensor) -> torch.Tensor:
    """Per-output-channel absmax quantization to a 4-bit signed grid."""
    scale = w.abs().amax(dim=-1, keepdim=True) / 7.0
    scale = scale.clamp_min(1e-8)
    return (w / scale).round().clamp(-7, 7) * scale


class QuantLinear(nn.Module):
    def __init__(self, lin: nn.Linear):
        super().__init__()
        self.weight = lin.weight
        self.bias = lin.bias

    def forward(self, x):
        return nn.functional.linear(x, fake_quant_4bit(self.weight),
                                    self.bias)


def qat_convert(module: nn.Module) -> nn.Module:
    """Replace every nn.Linear with a 4-bit fake-quant version, in place.
    Used for the QAT finetune stage before deployment."""
    for name, child in list(module.named_children()):
        if isinstance(child, nn.Linear):
            setattr(module, name, QuantLinear(child))
        else:
            qat_convert(child)
    return module
