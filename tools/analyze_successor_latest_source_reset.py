"""Actual nine-close source forensics; not a new strategy or trade gate."""
import argparse
import base64
from decimal import Decimal as D
import gzip
import hashlib
import json
from datetime import datetime
from pathlib import Path
from research_lab.cpc_successor_v1 import impulse_origin_v3 as origin

FILES = {
    'snapshot': 'successor_current_loss_delta_20261013T0318_v1.json',
    'sources': 'successor_latest_closure_sources_20261013_v1.json',
    'followups': 'successor_latest_public_followups_20261013_v1.json',
    'first': 'successor_one_first_leg_decision_20261013_v1.json',
    'trace': 'successor_one_decision_trace_20261013_v1.json',
}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=False, allow_nan=False).encode()


def archive_bars(archive):
    raw = gzip.decompress(base64.b64decode(archive['gzip_base64'], validate=True))
    if len(raw) != archive['raw_bytes'] or hashlib.sha256(raw).hexdigest() != archive['raw_sha256']:
        raise ValueError('original_work_archive_changed')
    return json.loads(raw)['work']['source']['bars']


def millis(value):
    return int(datetime.fromisoformat(value).timestamp() * 1000)


def public_touch(receipts, symbol, opened, closed, stop):
    bars = sorted((r['receipt'] for r in receipts if r['receipt']['symbol'] == symbol
                   and r['receipt']['close_time'] >= opened
                   and r['receipt']['open_time'] <= closed), key=lambda b: b['close_time'])
    if len({b['close_time'] for b in bars}) != len(bars):
        raise ValueError('duplicate_public_bar')
    hits = [b for b in bars if D(b['high']) >= stop]
    fully_inside = [b for b in hits if b['open_time'] >= opened and b['close_time'] <= closed]
    received_before = [b for b in fully_inside if b['received_at_ms'] <= closed]
    return dict(public_price_role='PUBLIC_CLOSED_5M_NOT_DEMO_MARK',
                crossing_in_overlapping_exit_bar=bool(hits),
                fully_post_entry_pre_exit_bar_crossing=bool(fully_inside),
                receipt_known_before_private_exit=bool(received_before),
                first_cross_bar_close=hits[0]['close_time'] if hits else None,
                exact_private_trigger_cause_verified=False)


def analyze(folder):
    hashes = {k: hashlib.sha256((folder / v).read_bytes()).hexdigest() for k, v in FILES.items()}
    inputs = {k: json.loads((folder / v).read_bytes()) for k, v in FILES.items()}
    if hashes['snapshot'] != 'b65e90feb70a0fc3e751650219e7d7341cdac2fcc23c54a2db89e8e12d55533b':
        raise ValueError('frozen_snapshot_required')
    source = inputs['sources']
    if source['snapshot_sha256'] != hashes['snapshot'] or inputs['followups']['parent_sha256'] != hashes['sources']:
        raise ValueError('source_parent_join_changed')
    rows = []
    for row in source['rows']:
        cash, signal, native = row['cash'], row['signal'], row['original_native_result']
        owner = inputs['snapshot']['new_owners'][row['candidate']]
        if cash != next(r for r in inputs['snapshot']['new_rows'] if r['successor_candidate_id'] == row['candidate']):
            raise ValueError('actual_cash_join')
        opened, closed = millis(cash['opened_at']), millis(cash['closed_at'])
        bars = archive_bars(row['original_input_archive'])
        if bars[-1]['close_time'] != signal['close_time'] or row['recorded_at_ms'] > opened:
            raise ValueError('source_time_or_bar_join')
        stop = D(owner['binding']['protection_spec']['stop_price'])
        protections = [p for p in owner['verified_protection'] if p['orderType'] == 'STOP_MARKET']
        if len(protections) != 1 or protections[0]['reduceOnly'] is not True:
            raise ValueError('original_verified_stop_required')
        exchange_stop = D(protections[0]['triggerPrice'])
        measured = dict(symbol=cash['symbol'], candidate=row['candidate'], outcome=cash['outcome'],
                        opened=opened, closed=closed, net_usdt=str(D(str(cash['net_pnl_usdt']))),
                        side=cash['side'], native_decision=native['decision_time'],
                        native_level=str(native['frozen_breakout_level']),
                        source_stop=str(native['stop_price']), draft_bound_stop=str(stop),
                        original_exchange_stop=str(exchange_stop),
                        favourable_short_fill=D(str(cash['entry_price'])) >= D(signal['entry_reference']))
        if cash['outcome'] == 'stop':
            measured['public_stop_compatibility'] = public_touch(inputs['followups']['receipts'],
                cash['symbol'], opened, closed, max(exchange_stop, D(str(native['stop_price']))))
        rows.append(measured)
    first = inputs['first']['original_pattern']
    if hashlib.sha256(canonical(first['event'])).hexdigest() != first['record_sha256']:
        raise ValueError('original_first_pattern_hash')
    firstbars = archive_bars(first['event']['aggressor_flow_evidence'])
    result = first['event']['results']['short']
    level = D(str(result['frozen_breakout_level']))
    post = [b for b in firstbars if b['close_time'] > result['decision_time']]
    firstcross = next(b for b in post if D(str(b['close'])) < level)
    returns = [b['close_time'] for b in post if b['close_time'] > firstcross['close_time'] and D(str(b['close'])) >= level]
    if not returns or D(str(post[-1]['close'])) >= level or result['status'] != 'INVALIDATED':
        raise ValueError('historical_return_poison_predicate_not_reproduced')
    trace = []
    for item in inputs['trace']['rows']:
        if hashlib.sha256(canonical(item['event'])).hexdigest() != item['record_sha256']:
            raise ValueError('trace_original_hash')
        e = item['event']; r = e['results']['short']
        trace.append(dict(close=e['close_time'], status=r['status'], reasons=r['reason_codes']))
    one = sorted((r for r in source['rows'] if r['cash']['symbol'] == 'ONEUSDT'), key=lambda r:r['signal']['close_time'])
    state = origin.create('ONEUSDT'); seen = {}; legs = []
    for row in one:
        for bar in archive_bars(row['original_input_archive']):
            time = bar['close_time']
            if time in seen:
                if any(seen[time][key] != bar[key] for key in ('open','high','low','close')):
                    raise ValueError('overlapping_original_price_conflict')
                continue
            seen[time] = bar
            state = origin.advance(state, bar, as_of_ms=time)
        legs.append(origin.evidence(state, 'short'))
    if len(legs) != 2 or legs[0]['leg']['identity'] != legs[1]['leg']['identity']:
        raise ValueError('same_descriptive_leg_not_verified')
    return dict(schema_version='SuccessorActualSourceResetForensicsV1', input_hashes=hashes,
        actual_closures=rows, net_delta_usdt=str(sum(D(r['net_usdt']) for r in rows)),
        first_native_rejection=dict(clock=first['event']['close_time'], frozen_level=str(level),
            first_cross=firstcross['close_time'], historical_return_clocks=returns,
            current_close=str(post[-1]['close']), status=result['status'],
            current_close_outside_but_prior_return_still_invalidates=True),
        original_retained_trace=trace, one_continuous_price_owned_leg=legs,
        native_entry_ids_distinct=True, descriptive_leg_is_not_trade_authority=True,
        missing_pre_span_decisions_not_inferred=True, economic_cure_demonstrated=False,
        runtime_changes=0, market_requests=0, financial_writes=0)


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--folder', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True); args = parser.parse_args()
    result = analyze(args.folder)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, sort_keys=True, indent=2)
    print(json.dumps(dict(actual_closures=len(result['actual_closures']),
                         net_delta_usdt=result['net_delta_usdt'],
                         first_native_rejection=result['first_native_rejection'])))


if __name__ == '__main__':
    main()
