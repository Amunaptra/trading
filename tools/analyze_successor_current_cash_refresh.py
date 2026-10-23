import argparse
import hashlib
import json
from pathlib import Path
from tools.analyze_successor_current_loss_delta import analyze


def main():
    p=argparse.ArgumentParser()
    for k in ('snapshot','baseline','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();sraw=a.snapshot.read_bytes();braw=a.baseline.read_bytes()
    r=analyze(json.loads(sraw),json.loads(braw))
    r['source_sha256']=dict(snapshot=hashlib.sha256(sraw).hexdigest(),baseline=hashlib.sha256(braw).hexdigest())
    with a.output.open('x',encoding='utf-8') as out:json.dump(r,out,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in r.items() if k!='new_rows'}))


if __name__=='__main__':main()
