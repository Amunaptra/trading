"""Cold delta evidence; no exchange requests or trading/runtime mutations."""
import argparse
import hashlib
import json
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--capture-sources', action='store_true')
    parser.add_argument('--verify-sources', action='store_true')
    args = parser.parse_args()
    if args.capture_sources:
        stage = Path('/tmp/successor_heartbeat_20261018T0343')
        sys.path.insert(0, str(stage))
        import capture_sources
        path = stage / 'capture.json'
        raw = path.read_bytes()
        capture_sources.main(capture_path=path, input_pin=hashlib.sha256(raw).hexdigest(),
                             expected_count=len(json.loads(raw)['owners']), stage=stage)
        return
    if args.verify_sources:
        from tools.analyze_successor_post_clock_sources_20261017 import analyze
        base = Path('data_lake/research/successor_post_clock_delta_20261018_v1')
        raw = (base/'heartbeat_delta_20261018T0343.json').read_bytes()
        capture = json.loads(raw)
        source_raw = (base/'heartbeat_sources_20261018T0343_v1.json').read_bytes()
        result = analyze(capture,json.loads(source_raw),expected_count=2,
                         input_pin=hashlib.sha256(raw).hexdigest())
        result['sources_sha256'] = hashlib.sha256(source_raw).hexdigest()
        with (base/'heartbeat_source_analysis_20261018T0343_v1.json').open('x') as stream:
            json.dump(result,stream,sort_keys=True,indent=2)
        print(json.dumps({'reproduced':result['all_original_predicates_reproduced'],'count':result['count']}))
        return
    from tools.analyze_successor_post_clock_epoch_20261017 import analyze
    base = Path('data_lake/research/successor_post_clock_delta_20261018_v1')
    old = json.loads((base/'heartbeat_20261018T0245_v1.json').read_bytes())
    raw = (base/'heartbeat_20261018T0343_v1.json').read_bytes()
    new = json.loads(raw)
    prior = {r['candidate'] for r in old['owners'] if r['state']=='CLOSED'}
    delta = dict(new, owners=[r for r in new['owners'] if r['state']=='CLOSED' and r['candidate'] not in prior])
    result = analyze(delta, expected_count=len(delta['owners']))
    result.update(capture_sha256=hashlib.sha256(raw).hexdigest(), previous_boundary='heartbeat_20261018T0245_v1.json',
                  captured_at=new['captured_at'],original_sources_pending=True)
    for filename, payload in [('heartbeat_delta_20261018T0343.json',delta),
                              ('heartbeat_analysis_20261018T0343_v1.json',result)]:
        with (base/filename).open('x') as stream:
            json.dump(payload,stream,sort_keys=True,indent=2)
    print(json.dumps(result['all_post_repair_account_cash']))


if __name__=='__main__':
    main()
