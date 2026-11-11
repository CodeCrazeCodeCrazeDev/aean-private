"""Check reviewed local training text without training or displaying its content."""
import argparse
import json
from pathlib import Path
from training.corpus_gate import load_reviewed_corpus


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('review',type=Path);p.add_argument('--purpose',choices=['language','tokenizer'],required=True)
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    texts,receipt=load_reviewed_corpus(args.review,purpose=args.purpose)
    with args.out.open('x',encoding='utf-8') as f:
        json.dump(dict(receipt=receipt,text_count=len(texts),training_steps=0,new_spending=0),f,indent=2)
    print(f'Admitted {len(texts)} text files for review. Training steps: 0. Receipt: {args.out}')


if __name__=='__main__':main()
