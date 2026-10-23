"""Bounded frozen-capture delta accounting; no live imports, API or order writes."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from tools.analyze_successor_post_clock_epoch_20261017 import analyze


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--previous', type=Path, required=True)
    parser.add_argument('--current', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    captures = []
    pins = []
    for path in (args.previous,args.current):
        if path.stat().st_size > 16*1024**2:
            raise ValueError('capture_bound')
        raw = path.read_bytes()
        captures.append(json.loads(raw))
        pins.append(hashlib.sha256(raw).hexdigest())
    before,current = captures
    if (before['epoch_started_at_ms'] != current['epoch_started_at_ms']
        or before['observed_at_ms'] >= current['observed_at_ms']):
        raise ValueError('same_epoch_forward_boundary_required')
    previous_ids = {row['candidate'] for row in before['owners'] if row['state']=='CLOSED'}
    new_closed = [row for row in current['owners'] if row['state']=='CLOSED' and row['candidate'] not in previous_ids]
    result = analyze(dict(current,owners=new_closed),expected_count=len(new_closed)) if new_closed else None
    output = dict(previous=args.previous.name,previous_sha256=pins[0],current=args.current.name,
                  current_sha256=pins[1],captured_at=current['captured_at'],
                  delta=result,new_closed_count=len(new_closed),
                  states=dict(Counter(row['state'] for row in current['owners'])),
                  original_source_replay_performed=False,
                  open_unknown_winners_incidents_retained_in_capture=True,
                  exchange_requests=0,runtime_changes=0,financial_writes=0)
    with args.output.open('x') as stream:
        json.dump(output,stream,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in output.items() if k!='delta'}))


if __name__=='__main__':
    main()
