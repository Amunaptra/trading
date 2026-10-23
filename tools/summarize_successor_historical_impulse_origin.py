"""Rehash full declared symbol reports and produce the same bounded summary."""
import argparse,json
from pathlib import Path
from tools.analyze_successor_historical_impulse_origin import summarize,sha


def main():
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();result=summarize(a.root)
    with a.output.open('x',encoding='utf-8') as stream:json.dump(result,stream,indent=2)
    print(json.dumps(dict(births=result['total_births'],sha256=sha(a.output),groups=result['groups'])))


if __name__=='__main__':main()
