"""Bounded report view of an immutable cold model result; not a live API."""
import argparse
import hashlib
import json
from pathlib import Path


def main():
    p=argparse.ArgumentParser();p.add_argument('input',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    raw=a.input.read_bytes();r=json.loads(raw)
    result={k:v for k,v in r.items() if k!='predictions'}
    result.update(prediction_count=len(r['predictions']),result_sha256=hashlib.sha256(raw).hexdigest(),
        view_role='COLD_BOUNDED_SUMMARY_NOT_RAW_MODEL_OR_RUNTIME_TRUTH')
    with a.output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps(dict(predictions=len(r['predictions']),result_sha256=result['result_sha256'])))


if __name__=='__main__':main()
