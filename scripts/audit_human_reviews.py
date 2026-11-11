"""Audit actual paired review logs; missing measurements remain incomplete."""
import argparse
import json
from pathlib import Path
from eval.review_measurements import audit_reviews


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--protocol',type=Path,required=True);p.add_argument('--records',type=Path,required=True)
    p.add_argument('--implementation-hash',required=True);p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    report=audit_reviews(json.loads(args.protocol.read_text(encoding='utf-8')),
                         json.loads(args.records.read_text(encoding='utf-8')),
                         implementation_hash=args.implementation_hash)
    with args.out.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
    print(json.dumps(dict(measurement_integrity=report['measurement_integrity'],ready_for_acceptance=report['ready_for_acceptance'])))


if __name__=='__main__':main()
