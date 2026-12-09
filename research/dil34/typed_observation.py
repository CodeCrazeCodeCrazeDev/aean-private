"""Research-only current observation envelope. Not a transition predictor or authorization."""
import math
import struct
from dataclasses import dataclass

GRID_MASK = (1 << 11) - 1

def cash_token(cash):
    # Match the original normalized float32 feature prior to quantization.
    f32 = struct.unpack('f', struct.pack('f', cash / 5.0))[0]
    return min(15, max(0, int(f32 * 16)))

@dataclass(frozen=True)
class Observation:
    tokens: tuple
    cash: float
    burn: float
    month: int
    horizon: int
    terminal: bool
    mask: int

    def __post_init__(self):
        if type(self.tokens) is not tuple or len(self.tokens) != 19:
            raise ValueError('token shape')
        if any(type(t) is not int or not 16*i <= t < 16*(i+1) for i,t in enumerate(self.tokens)):
            raise ValueError('token range')
        for name in ('cash','burn'):
            v=getattr(self,name)
            if type(v) not in (int,float) or not math.isfinite(v):
                raise ValueError(name)
        if self.burn < 0: raise ValueError('negative burn')
        if type(self.month) is not int or type(self.horizon) is not int or not 0<=self.month<=self.horizon or self.horizon<1:
            raise ValueError('month/horizon')
        if type(self.terminal) is not bool: raise ValueError('terminal type')
        if type(self.mask) is not int or not 0<=self.mask<=GRID_MASK:
            raise ValueError('mask type/range')
        try:
            if cash_token(self.cash)!=self.tokens[0]: raise ValueError('cash bin mismatch')
        except (OverflowError,struct.error) as exc: raise ValueError('cash float32 overflow') from exc
        if self.terminal:
            if self.mask: raise ValueError('terminal mask')
        elif self.cash<=0 or self.month>=self.horizon or not self.mask:
            raise ValueError('invalid live envelope')

    @property
    def cash_positive(self): return self.cash > 0
    @property
    def runway(self): return self.cash/max(self.burn,1e-3)

    @classmethod
    def from_json(cls, d):
        if type(d) is not dict or set(d)!=set(cls.__dataclass_fields__):
            raise ValueError('schema')
        if type(d['tokens']) is not list: raise ValueError('token JSON array')
        return cls(**{**d,'tokens':tuple(d['tokens'])})


def token_cash_status(tokens):
    # Zero includes negative, zero and small positive cash; never infer done.
    return 'UNKNOWN' if tokens[0]==0 else 'POSITIVE'
