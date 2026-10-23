"""Cold-only MAGIC source decision replay; no financial or runtime writes."""
import argparse
import hashlib
import json
from pathlib import Path
import sys


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--nas-capture',action='store_true')
    parser.add_argument('--verify',action='store_true')
    args=parser.parse_args()
    if args.nas_capture:
        stage=Path('/tmp/successor_heartbeat_20261018T0650')
        sys.path.insert(0,str(stage))
        import capture_successor_post_clock_sources_20261017 as capture_sources
        path=stage/'capture.json'
        capture_sources.main(capture_path=path,input_pin=hashlib.sha256(path.read_bytes()).hexdigest(),
                             expected_count=1,stage=stage)
        return
    base=Path('data_lake/research/successor_post_clock_delta_20261018_v1')
    if args.verify:
        from tools.analyze_successor_post_clock_sources_20261017 import analyze
        raw=(base/'heartbeat_delta_20261018T0650.json').read_bytes()
        source=(base/'heartbeat_sources_20261018T0650_v1.json').read_bytes()
        result=analyze(json.loads(raw),json.loads(source),expected_count=1,input_pin=hashlib.sha256(raw).hexdigest())
        result['sources_sha256']=hashlib.sha256(source).hexdigest()
        with (base/'heartbeat_source_analysis_20261018T0650_v1.json').open('x') as stream:
            json.dump(result,stream,sort_keys=True,indent=2)
        print(json.dumps(result,indent=2))
        return
    before=json.loads((base/'heartbeat_20261018T0545_v1.json').read_bytes())
    current=json.loads((base/'heartbeat_20261018T0650_v1.json').read_bytes())
    prior={row['candidate'] for row in before['owners'] if row['state']=='CLOSED'}
    rows=[row for row in current['owners'] if row['state']=='CLOSED' and row['candidate'] not in prior]
    if len(rows)!=1 or rows[0]['owner']['symbol']!='MAGICUSDT':
        raise ValueError('frozen_delta_identity')
    with (base/'heartbeat_delta_20261018T0650.json').open('x') as stream:
        json.dump(dict(current,owners=rows),stream,sort_keys=True,indent=2)


if __name__=='__main__':
    main()
