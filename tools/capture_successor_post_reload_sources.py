"""Read original events for every frozen post-reload closure, not a new gate.

Cold positive-record locator only. Segment endpoints are not absence evidence.
No exchange calls, live writes, or new collection. Outputs are create-only.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0, str(ROOT))
import tools
tools.__path__ = [str(STAGE / 'tools'), *tools.__path__]
from tools.capture_successor_short_cluster_sources import record, endpoints, canonical, sha, MAX_ROW, FIVE
from tools.capture_successor_eleven_sources import validate


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    if args.output.resolve().parent != STAGE or args.output.exists():
        raise ValueError('new_stage_output')
    names = ['successor_change_epochs_20261014_v1.json',
             'successor_current_loss_delta_20261014T1740_v1.json']
    raw = [(STAGE / n).read_bytes() for n in names]
    review, snapshot = map(json.loads, raw)
    if sha(raw[1]) != '74a2a1920b6edd3f77008b23a7beef72fbacfb80525c79951c8de6cdaf3e76a5':
        raise ValueError('snapshot_pin')
    cash = {r['successor_candidate_id']: r for r in snapshot['new_rows']}
    wanted = {}
    for row in review['rows']:
        if row['source_epoch'] != 'AFTER_READ_RELOAD':
            continue
        cid = row['candidate']
        signal = snapshot['new_owners'][cid]['intent']['successor_signal_plan']
        key = (row['symbol'], signal['close_time'], signal['source_evidence_id'])
        if key in wanted:
            raise ValueError('duplicate_source')
        wanted[key] = dict(cash=cash[cid], signal=signal)
    if len(wanted) != 5:
        raise ValueError('all_five_post_reload_closures')
    lake = ROOT / 'data_lake/cpc_successor/entry_v2_coverage'
    envelope = json.loads((lake / 'durable_head.json').read_bytes())
    head = envelope['head']
    if sha(canonical(head)) != envelope['head_sha256']:
        raise ValueError('head_checksum')
    selected = []
    for day in sorted({datetime.fromtimestamp(k[1]/1000, timezone.utc).date().isoformat() for k in wanted}):
        if day > head['day']:
            raise ValueError('uncommitted_day')
        clocks = [k[1] for k in wanted if datetime.fromtimestamp(k[1]/1000, timezone.utc).date().isoformat() == day]
        paths = sorted((lake / ('date=' + day)).glob('segment=*.jsonl'))
        if not 0 < len(paths) <= 128:
            raise ValueError('segment_bound')
        headers = []
        for path in paths:
            number = int(path.stem.split('=')[1])
            if day == head['day'] and number > head['segment']:
                continue
            limit = head['segment_bytes'] if day == head['day'] and number == head['segment'] else path.stat().st_size
            headers.append(endpoints(path, limit))
        choices = [i for i, h in enumerate(headers) if any(
            min(h['first_recorded_ms'], h['last_recorded_ms']) <= t + FIVE
            and max(h['first_recorded_ms'], h['last_recorded_ms']) >= t for t in clocks)]
        selected.extend(headers[j] for j in sorted({j for i in choices for j in (i-1, i, i+1) if 0 <= j < len(headers)}))
    budget = sum(h['committed_bytes'] for h in selected)
    if not selected or budget > 512 * 1024**2:
        raise ValueError('bounded_cold_read')
    needle = re.compile(b'|'.join(re.escape(k[2].encode()) for k in wanted))
    found, scans = {}, []
    for h in selected:
        pos = 0
        with Path(h['path']).open('rb') as stream:
            while pos < h['committed_bytes']:
                offset = pos
                line = stream.readline(min(MAX_ROW+1, h['committed_bytes']-pos))
                pos += len(line)
                if not line.endswith(b'\n') or len(line) > MAX_ROW:
                    raise ValueError('committed_row_bound')
                if b'"kind":"PATTERN_EVALUATION"' not in line or not needle.search(line):
                    continue
                event, claimed = record(line)
                key = (event['symbol'], event['close_time'], event['aggressor_flow_evidence']['price_evidence_id'])
                if key not in wanted:
                    continue
                if key in found:
                    raise ValueError('duplicate_original_event')
                pointer = dict(path=h['path'], offset=offset, bytes=len(line), record_sha256=claimed)
                found[key] = validate(event, claimed, pointer, wanted[key])
        scans.append(h)
        print(json.dumps(dict(segment=h['path'], matched=len(found), expected=len(wanted))), flush=True)
    missing = [dict(symbol=k[0], close_time=k[1], source_evidence_id=k[2]) for k in wanted if k not in found]
    result = dict(expected=len(wanted), matched=len(found), missing=missing,
        rows=sorted(found.values(), key=lambda r: r['cash']['opened_at']),
        inputs={n: sha(b) for n, b in zip(names, raw)}, captured_head=envelope,
        scanned_bytes=budget, scans=scans, full_birth_cohort_included=False,
        absence_inferred=False, full_chain_verified=False, financial_writes=0,
        exchange_requests=0, runtime_authority='NONE', economic_validation=False)
    with args.output.open('x', encoding='utf-8') as f:
        json.dump(result, f, sort_keys=True, indent=2)
    print(json.dumps(dict(matched=len(found), missing=missing, scanned_bytes=budget)))
    if missing:
        raise SystemExit(2)


if __name__ == '__main__':
    main()
