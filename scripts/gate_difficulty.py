"""Runner: python -B scripts/gate_difficulty.py"""
import sys
import time

sys.path.insert(0, '.')
from eval import gate_difficulty as gd

if __name__ == '__main__':
    t0 = time.perf_counter()
    result = gd.run(out_path='data/gate_difficulty.json')
    print('protocol:', result['protocol_id'])
    print('beta1-vs-bigram position-controlled per seed:',
          {k: round(v, 4) for k, v in result['beta1_bigram_posctrl_per_seed'].items()})
    print('consistent with difficulty-adaptation annotation:',
          result['consistent_with_annotation'])
    print('elapsed', round(time.perf_counter() - t0, 1), 's')
