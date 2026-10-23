"""Original evidence for ALL frozen28 closures; bounded positive pointers first."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path('/mnt/SlotEng/Project/trading')
OLD = Path('/tmp/successor_impulse_origin_20261010')
STAGE = Path('/tmp/successor_cash_contract_20261016')
sys.path.insert(0, str(ROOT))
import tools
tools.__path__ = [str(OLD/'tools'), *tools.__path__]
from tools.capture_successor_joint_sources import read_positive_ranges
from tools.capture_successor_short_cluster_sources import record, endpoints, canonical, sha, MAX_ROW, FIVE
from tools.capture_successor_eleven_sources import validate


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--resume', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--snapshot', type=Path, default=OLD/'successor_current_loss_delta_20261016T1350_v1.json')
    parser.add_argument('--review', type=Path, default=STAGE/'successor_fresh_closure_attribution_20261016T1350_v2.json')
    parser.add_argument('--snapshot-sha', default='9ca0edc48ad51d0bddf0d6fa04e3b9520b78bc47aee80347721664692d5977be')
    parser.add_argument('--review-sha', default='dc3ae04117986745620fe2c5604787e0146c329b2c549f51f2cd5e2e6b729c00')
    parser.add_argument('--expected', type=int, default=28)
    args = parser.parse_args()
    if args.output.resolve().parent != STAGE or args.output.exists():
        raise ValueError('new_cold_output')
    os.nice(15)
    snapshot, review = args.snapshot.resolve(), args.review.resolve()
    if snapshot.parent != OLD or review.parent not in (OLD, STAGE) or not 1 <= args.expected <= 256:
        raise ValueError('cold_input_scope')
    raw = snapshot.read_bytes(); reviewed = review.read_bytes()
    if sha(raw) != args.snapshot_sha or sha(reviewed) != args.review_sha:
        raise ValueError('frozen_population_hash')
    s = json.loads(raw); r = json.loads(reviewed)
    cash = {x['successor_candidate_id']:x for x in s['new_rows']}
    wanted = {}
    for row in r['rows']:
        cid = row['candidate']; c = cash[cid]
        if any(str(c[k]) != str(row[j]) for k,j in [('symbol','symbol'),('side','side'),('outcome','outcome'),('net_pnl_usdt','net')]):
            raise ValueError('review_cash_identity')
        signal = s['new_owners'][cid]['intent']['successor_signal_plan']
        key = c['symbol'],signal['close_time'],signal['source_evidence_id']
        if key in wanted:
            raise ValueError('duplicate_target')
        wanted[key] = dict(cash=c,signal=signal)
    if len(wanted) != args.expected:
        raise ValueError('whole_frozen_cohort_required')
    lake = ROOT/'data_lake/cpc_successor/entry_v2_coverage'
    headraw = (lake/'durable_head.json').read_bytes()
    if len(headraw)>4096:
        raise ValueError('head_bound')
    envelope = json.loads(headraw); head = envelope['head']
    if sha(canonical(head)) != envelope['head_sha256']:
        raise ValueError('head_identity')
    days = {datetime.fromtimestamp(k[1]/1000,timezone.utc).strftime('%Y-%m-%d') for k in wanted}
    headers = []
    for day in sorted(days):
        if day > head['day']:
            raise ValueError('uncommitted_day')
        paths = sorted((lake/('date='+day)).glob('segment=*.jsonl'))
        if not 0<len(paths)<=128:
            raise ValueError('day_segment_bound')
        for path in paths:
            number = int(path.stem.split('=')[1])
            if day == head['day'] and number>head['segment']:
                continue
            limit = head['segment_bytes'] if day==head['day'] and number==head['segment'] else path.stat().st_size
            headers.append(endpoints(path,limit))
    selected = [h for h in headers if any(min(h['first_recorded_ms'],h['last_recorded_ms'])<=k[1]+FIVE
                  and max(h['first_recorded_ms'],h['last_recorded_ms'])>=k[1] for k in wanted)]
    found = {}; scans = []; budget = 0
    if args.resume:
        previous_raw = args.resume.read_bytes(); previous = json.loads(previous_raw)
        if previous['snapshot_sha256'] != sha(raw) or previous['review_sha256'] != sha(reviewed):
            raise ValueError('resume_identity')
        for item in previous['rows']:
            p = item['pointer']
            with Path(p['path']).open('rb') as stream:
                stream.seek(p['offset']); line = stream.read(p['bytes'])
            event, claimed = record(line)
            key = event['symbol'],event['close_time'],event['aggressor_flow_evidence']['price_evidence_id']
            if claimed != p['record_sha256'] or key in found:
                raise ValueError('resume_pointer')
            found[key] = validate(event,claimed,p,wanted[key])
            if found[key] != item:
                raise ValueError('resume_content')
        missing = {k:v for k,v in wanted.items() if k not in found}
        selected = [h for h in selected if any(min(h['first_recorded_ms'],h['last_recorded_ms'])<=k[1]+FIVE
                    and max(h['first_recorded_ms'],h['last_recorded_ms'])>=k[1] for k in missing)]
        budget = sum(h['committed_bytes'] for h in selected)
        if budget>2*1024**3:
            raise ValueError('full_unresolved_byte_bound')
        needle = re.compile(b'|'.join(re.escape(k[2].encode()) for k in missing)) if missing else None
        for h in selected:
            digest = __import__('hashlib').sha256()
            with Path(h['path']).open('rb') as stream:
                while stream.tell()<h['committed_bytes']:
                    offset=stream.tell(); line=stream.readline(min(MAX_ROW+1,h['committed_bytes']-offset));digest.update(line)
                    if not line.endswith(b'\n') or len(line)>MAX_ROW:
                        raise ValueError('complete_committed_row')
                    if b'"kind":"PATTERN_EVALUATION"' not in line or not needle.search(line):
                        continue
                    event,claimed=record(line)
                    key=event['symbol'],event['close_time'],event['aggressor_flow_evidence']['price_evidence_id']
                    if key not in missing:
                        continue
                    if key in found:
                        raise ValueError('duplicate_original_source')
                    p=dict(path=h['path'],offset=offset,bytes=len(line),record_sha256=claimed)
                    found[key]=validate(event,claimed,p,wanted[key])
            scans.append(dict(path=h['path'],bytes=h['committed_bytes'],sha256=digest.hexdigest()))
            print(json.dumps(dict(matched=len(found),expected=args.expected,segment=h['path'])),flush=True)
    else:
        found,scans,budget = read_positive_ranges(selected,wanted)
    result = dict(expected=args.expected,matched=len(found),rows=sorted(found.values(),key=lambda x:x['cash']['opened_at']),
                  missing=[dict(symbol=k[0],close_time=k[1],source_evidence_id=k[2]) for k in wanted if k not in found],
                  snapshot_sha256=sha(raw),review_sha256=sha(reviewed),captured_head=envelope,
                  scans=scans,scanned_bytes=budget,resume_parent_sha256=sha(previous_raw) if args.resume else None,
                  implementation_sha256=sha(Path(__file__).read_bytes()),all_outcomes_retained=True,
                  absence_inferred=False,full_chain_verified=False,runtime_changes=0,financial_writes=0,exchange_requests=0)
    with args.output.open('x') as out:
        json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','scans','captured_head')}))


if __name__ == '__main__':
    main()
