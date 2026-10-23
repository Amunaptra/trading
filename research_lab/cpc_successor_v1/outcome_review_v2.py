"""Cold, bounded PUBLIC candle-path review; never fills, orders or live inputs.

Frozen market joins retain fixed book entry/SL/TP. Actual admission occurs a few
seconds after the signal close: a touch in that first partial candle is unknown.
No same-bar ordering, missing candles, missing fees, or execution is invented.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import time

FIVE = 300_000
HOUR = 3_600_000
MAX_BYTES = 512 * 1024 * 1024
MAX_ROWS = 150_000
MAX_RECEIPTS = 100_000
MAX_CANDIDATES = 4096
SCHEMA = 'CPCSuccessorPublicPathReviewV2'


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=False, allow_nan=False).encode()


def sha(value):
    return hashlib.sha256(value).hexdigest()


def number(value):
    if type(value) not in (str, int, float):
        raise ValueError('invalid_numeric_type')
    result = float(value)
    if not math.isfinite(result) or result <= 0:
        raise ValueError('nonpositive_or_nonfinite_price')
    return result


def clock(value):
    if type(value) is not int or value <= 0:
        raise ValueError('invalid_clock')
    return value


def label_path(candidate, receipts, *, horizon_bars=288, as_of_ms):
    """Bounded 24h CLOSED-bar window, not exact join+24h lifecycle/time exit."""
    if type(horizon_bars) is not int or not 1 <= horizon_bars <= 288:
        raise ValueError('horizon_bound')
    sign = 1 if candidate['side'] == 'long' else -1 if candidate['side'] == 'short' else 0
    if not sign:
        raise ValueError('invalid_side')
    close = clock(candidate['close_time'])
    joined = clock(candidate['joined_at_ms'])
    now = clock(as_of_ms)
    if close % FIVE != FIVE-1 or not close < joined < close+15_000 or joined > now:
        raise ValueError('candidate_clock_or_expiry')
    entry, stop, target = (number(candidate[k]) for k in ('entry', 'stop', 'target'))
    risk = sign*(entry-stop)
    reward = sign*(target-entry)
    if risk <= 0 or reward <= 0:
        raise ValueError('fixed_geometry_invalid')
    result = dict(state=None, observed_bars=0, confirmed_post_join_mfe_r=0.0,
                  confirmed_post_join_mae_r=0.0, first_partial_bar_excluded_from_extrema=True,
                  gross_target_r=reward/risk, horizon_bars=horizon_bars,
                  window_end_ms=close+horizon_bars*FIVE,
                  fill_proven=False, economic_validation=False)
    for index in range(1, horizon_bars+1):
        end = close+index*FIVE
        if end >= now:
            return dict(result, state='PENDING_CLOSED_BAR', next_required_close=end)
        receipt = receipts.get((candidate['symbol'], end))
        if receipt is None:
            return dict(result, state='SOURCE_GAP', missing_close_time=end)
        if receipt.get('conflict'):
            return dict(result, state='CONFLICTING_SOURCE', missing_close_time=end)
        try:
            if (receipt['symbol'] != candidate['symbol'] or receipt['timeframe'] != '5m'
                    or receipt['market_environment'] != 'binance_usdm_public'
                    or receipt['closed'] is not True
                    or receipt['receipt_origin'] != 'LIVE_WS_CLOSED_EVENT'
                    or clock(receipt['close_time']) != end
                    or clock(receipt['open_time']) != end-FIVE+1
                    or not end < clock(receipt['received_at_ms']) <= now):
                raise ValueError('receipt_contract_invalid')
            high, low = number(receipt['high']), number(receipt['low'])
            open_, close_ = number(receipt['open']), number(receipt['close'])
            if not low <= min(open_,close_) <= max(open_,close_) <= high:
                raise ValueError('receipt_ohlc_invalid')
        except (KeyError, ValueError, TypeError) as exc:
            return dict(result, state='INVALID_SOURCE', source_error=str(exc), missing_close_time=end)
        tp = high >= target if sign > 0 else low <= target
        sl = low <= stop if sign > 0 else high >= stop
        result['observed_bars'] = index
        if index == 1 and (tp or sl):
            return dict(result, state='FIRST_PARTIAL_BAR_TOUCH_AMBIGUOUS',
                        stop_touched=sl, target_touched=tp, touch_bar_close=end)
        if index > 1:
            result['confirmed_post_join_mfe_r'] = max(result['confirmed_post_join_mfe_r'],
                ((high-entry) if sign > 0 else (entry-low))/risk)
            result['confirmed_post_join_mae_r'] = min(result['confirmed_post_join_mae_r'],
                ((low-entry) if sign > 0 else (entry-high))/risk)
        if tp or sl:
            return dict(result, state='SAME_BAR_STOP_TARGET_AMBIGUOUS' if tp and sl else
                        'TARGET_TOUCH_FIRST' if tp else 'STOP_TOUCH_FIRST',
                        touch_bar_open=end-FIVE+1, touch_bar_close=end)
    return dict(result, state='NO_TOUCH_24H_CLOSED_BAR_WINDOW',
                exact_time_exit_unobserved=True)


def read_audit(root):
    receipts = {}; candidates = {}; captured = []; verified_rows = 0
    generations = []; total_bytes = 0
    for scope in ('entry_v2_pilot', 'entry_v2_coverage'):
        previous = None; generation = None
        files = sorted((root/'data_lake/cpc_successor'/scope).glob('date=*/*.jsonl'))
        if len(files) > 64:
            raise ValueError('audit_file_bound')
        for path in files:
            limit = path.stat().st_size
            total_bytes += limit
            if total_bytes > MAX_BYTES:
                raise ValueError('cold_review_byte_bound')
            digest = hashlib.sha256(); consumed = 0
            with path.open('rb') as stream:
                while stream.tell() < limit:
                    raw = stream.readline(1_000_001)
                    if stream.tell() > limit or not raw.endswith(b'\n'):
                        break  # Only uncommitted append tail; never parse/recover/mutate it.
                    if len(raw) > 1_000_000 or verified_rows >= MAX_ROWS:
                        raise ValueError('cold_review_row_bound')
                    row = json.loads(raw); claim = row.pop('record_sha256')
                    if row['previous_record_sha256'] != previous or sha(canonical(row)) != claim:
                        raise ValueError('audit_chain_mismatch')
                    if (row.get('runtime_authority') != 'NONE' or row.get('execution_authority') != 'NONE'
                            or row.get('eligible_for_execution') is not False):
                        raise ValueError('audit_authority_invalid')
                    previous = claim; verified_rows += 1; consumed += len(raw); digest.update(raw)
                    kind = row['kind']
                    if kind.endswith('STARTED'):
                        generation = dict(scope=scope, started_at_ms=row['recorded_at_ms'],
                            membership_sha256=row.get('membership_sha256'),
                            policy_sha256=row.get('policy_sha256'),
                            entry_policy_sha256=row.get('entry_policy_sha256'))
                        generations.append(generation)
                    if generation is None:
                        raise ValueError('audit_generation_missing')
                    if any(row.get(k,generation[k]) != generation[k] for k in (
                            'policy_sha256','entry_policy_sha256','membership_sha256')):
                        raise ValueError('mixed_generation_policy')
                    if kind == 'LIVE_CLOSED_RECEIPT':
                        r = row['receipt']; key = (r['symbol'], r['close_time'])
                        kept = {k:r.get(k) for k in ('symbol','close_time','open_time','open','high','low','close',
                            'timeframe','market_environment','closed','receipt_origin','received_at_ms')}
                        prior = receipts.get(key)
                        if prior is not None:
                            if any(prior[k] != kept[k] for k in ('open','high','low','close','open_time')):
                                prior['conflict'] = True
                            elif not prior.get('conflict') and kept['received_at_ms'] < prior['received_at_ms']:
                                receipts[key] = kept
                        else:
                            receipts[key] = kept
                        if len(receipts) > MAX_RECEIPTS:
                            raise ValueError('receipt_memory_bound')
                    if kind != 'MARKET_JOB_RESULT':
                        continue
                    result = row['result']
                    for side, join in result.get('joins', {}).items():
                        if join.get('status') != 'ENTRY_MARKET_WINDOW_OBSERVED':
                            continue
                        geometry = join['current_geometry']; close = clock(result['close_time'])
                        delay = clock(geometry['close_to_join_ms'])
                        key = (result['symbol'], side, close)
                        candidate = dict(symbol=result['symbol'],side=side,close_time=close,
                            joined_at_ms=close+delay, entry=geometry['entry_vwap'],
                            stop=geometry['stop_price'],target=geometry['target_price'],
                            estimated_cost_r=join['cost']['estimated_cost_r'],
                            geometry_evidence_sha256=sha(canonical(geometry)),
                            join_evidence_id=join['evidence_id'], audit_record_sha256=claim,
                            generation=generation)
                        candidate['observation_id'] = sha(canonical(list(key)))
                        if key in candidates:
                            if candidates[key]['join_evidence_id'] != candidate['join_evidence_id']:
                                raise ValueError('duplicate_candidate_evidence_conflict')
                        else:
                            candidates[key] = candidate
                        if len(candidates) > MAX_CANDIDATES:
                            raise ValueError('candidate_memory_bound')
            captured.append(dict(path=str(path.relative_to(root)), captured_bytes=consumed,
                                 stat_size_at_capture=limit, sha256=digest.hexdigest(),
                                 last_verified_audit_hash=previous))
    return list(candidates.values()), receipts, captured, generations, verified_rows


def summary(items):
    resolved=[i for i in items if i['public_path']['state'] in ('TARGET_TOUCH_FIRST','STOP_TOUCH_FIRST')]
    gross=sum(i['public_path']['gross_target_r'] if i['public_path']['state']=='TARGET_TOUCH_FIRST' else -1.0 for i in resolved)
    costs=sum(float(i['estimated_cost_r']) for i in resolved)
    if not math.isfinite(costs) or any(float(i['estimated_cost_r'])<0 for i in resolved):
        raise ValueError('frozen_cost_invalid')
    return dict(observations=len(items), states=dict(Counter(i['public_path']['state'] for i in items)),
        resolved_public_paths=len(resolved), diagnostic_gross_r_sum=gross,
        frozen_estimated_cost_r_sum=costs, diagnostic_net_r_ex_funding_sum=gross-costs,
        diagnostic_net_r_mean_ex_funding=(gross-costs)/len(resolved) if resolved else None,
        economic_label='HYPOTHETICAL_BARRIER_R_MINUS_FROZEN_COST_NOT_REALIZED',
        by_side={side:dict(Counter(i['public_path']['state'] for i in items if i['side']==side))
                 for side in ('long','short')},
        distinct_symbols=sorted({i['symbol'] for i in items}),
        warning='Repeated and overlapping observations, NOT independent fills or PnL')


def review(root, *, as_of_ms=None, frozen_cohort=None):
    now = time.time_ns()//1_000_000 if as_of_ms is None else clock(as_of_ms)
    candidates, receipts, captured, generations, verified = read_audit(root)
    candidates.sort(key=lambda c:(c['close_time'],c['symbol'],c['side']))
    for candidate in candidates:
        candidate['public_path'] = label_path(candidate, receipts, as_of_ms=now)
    result = dict(schema_version=SCHEMA, verified_at_ms=now,
        verified_at_utc=datetime.fromtimestamp(now/1000,timezone.utc).isoformat(),
        runtime_authority='NONE', execution_authority='NONE', orders_enabled=False,
        exchange_requests=0, exchange_writes=0, economic_validation=False,
        horizon_contract='288_CLOSED_5M_BARS_AFTER_SIGNAL_CLOSE_NOT_EXACT_JOIN_24H',
        price_basis='PUBLIC_LAST_TRADE_OHLC_NOT_DEMO_FILL_OR_MARK_TRIGGER',
        captured_sources=captured, hash_verified_rows=verified,
        receipt_count=len(receipts), generations=generations, all_observation_summary=summary(candidates),
        observations=candidates, analysis_sha256=sha(Path(__file__).read_bytes()),
        limitations=['FIRST_PARTIAL_BAR_ORDER_UNOBSERVABLE','SAME_BAR_ORDER_UNOBSERVABLE',
            'NO_DEMO_BASIS_OR_FILLS','NO_FUNDING_OR_REALIZED_SLIPPAGE',
            'NO_OLD_GEOMETRY_OR_LIVE_POLICY_CHANGED','REPEATS_NOT_INDEPENDENT',
            'FIRST_PARTIAL_BAR_EXCLUDED_FROM_MFE_MAE','TOUCH_BAR_EXTREMA_NOT_PRE_EXIT_EXTREMA',
            'TIME_EXIT_NOT_INVENTED',
            'SOURCE_GAPS_NOT_BACKFILLED'])
    if frozen_cohort:
        raw = frozen_cohort.read_bytes(); frozen=json.loads(raw)
        keys=set()
        for scope in frozen['v2'].values():
            for g in scope['generations']:
                for p in g['passes']:
                    at = int(datetime.fromisoformat(p['close']).timestamp()*1000)
                    keys.add((p['symbol'],p['side'],at))
        selected=[c for c in candidates if (c['symbol'],c['side'],c['close_time']) in keys]
        if len(selected) != len(keys):
            raise ValueError('original_frozen_cohort_missing')
        # Original geometry is checked before labeling that earlier fixed cohort.
        for scope in frozen['v2'].values():
            for g in scope['generations']:
                for p in g['passes']:
                    at=int(datetime.fromisoformat(p['close']).timestamp()*1000)
                    c=next(c for c in selected if (c['symbol'],c['side'],c['close_time'])==(p['symbol'],p['side'],at))
                    if any(c[k]!=p['geometry'][v] for k,v in (('entry','entry_vwap'),('stop','stop_price'),('target','target_price'))):
                        raise ValueError('original_geometry_drift')
        result['original_frozen_cohort'] = dict(source_sha256=sha(raw),
            observation_ids=[c['observation_id'] for c in selected],summary=summary(selected))
    return result


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--frozen-cohort',type=Path)
    args=parser.parse_args()
    print(json.dumps(review(args.root.resolve(), frozen_cohort=args.frozen_cohort),
                     ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
