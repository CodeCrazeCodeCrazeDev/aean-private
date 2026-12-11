"""Runner: python -B scripts/indexer_quality.py"""
import sys
import time

sys.path.insert(0, '.')
from eval import indexer_quality as iq

if __name__ == '__main__':
    t0 = time.perf_counter()
    result = iq.run(out_path='data/indexer_quality.json')
    print('protocol:', result['protocol_id'])
    print('trained/random coverage: mean', round(result['mean_trained_over_random'], 3),
          'min', round(result['min_trained_over_random'], 3),
          'selective everywhere:', result['selective_everywhere'])
    print('elapsed', round(time.perf_counter() - t0, 1), 's')
