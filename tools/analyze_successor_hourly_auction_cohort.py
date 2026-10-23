"""Two streaming archive passes per symbol, bounded research, no network/orders."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal as D
import json
from pathlib import Path
from statistics import fmean
from tools.download_successor_minute_archives import SYMBOLS, MONTHS, sha
from tools.verify_successor_minute_archives import rows as archive_rows
from tools.analyze_successor_historical_price_layer import month_bounds
from research_lab.cpc_successor_v1 import hourly_auction_observer_v1 as observer

MINUTE = 60000
HOUR = 3600000
DAY = 86400000
DOWNLOAD_SHA = 'ec1e4f034606dc2900c5b46be3d85f91bf82997da4ed3f2baf2d3a59374c62fa'
NATIVE_SHA = 'c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'


def minutes(root, symbol, download):
    previous = None
    for month in MONTHS:
        name = f'{symbol}-1m-{month}.zip'
        pin = download['files'][name]['sha256']
        p = root/'data_lake/raw/binance_um/monthly/klines'/symbol/'1m'/name
        if sha(p) != pin:
            raise ValueError('archive_pin')
        start, end = month_bounds(month)
        count = 0
        for b in archive_rows(p):
            if b['open_time'] != start+count*MINUTE or b['close_time'] != b['open_time']+MINUTE-1:
                raise ValueError('minute_grid')
            if previous is not None and b['close_time']-previous != MINUTE:
                raise ValueError('cross_month_grid')
            previous = b['close_time']
            count += 1
            yield b
        if count != (end-start)//MINUTE or sha(p) != pin:
            raise ValueError('archive_count_or_drift')


def hours(stream):
    group = []
    for b in stream:
        group.append(b)
        if len(group) == 60:
            if group[0]['open_time'] % HOUR or group[-1]['close_time']-group[0]['open_time'] != HOUR-1:
                raise ValueError('hour_grid')
            yield dict(open_time=group[0]['open_time'], close_time=group[-1]['close_time'],
                open=float(group[0]['open']), high=float(max(x['high'] for x in group)),
                low=float(min(x['low'] for x in group)), close=float(group[-1]['close']),
                timeframe='1h',closed=True)
            group = []
    if group:
        raise ValueError('incomplete_hour')


def collect(symbol, stream, *, owner_model=observer):
    state = owner_model.create(symbol)
    records = []
    by_id = {}
    observations = []
    counts = Counter()
    n = 0
    for b in stream:
        result = owner_model.advance(state, b, as_of_ms=b['close_time'])
        state = result.state
        n += 1
        for event in result.events:
            counts[event['kind']] += 1
            identity = event.get('range_identity')
            if event['kind'] == 'RANGE_CANDIDATE':
                if identity in by_id:
                    raise ValueError('duplicate_range_birth')
                record = dict(event, symbol=symbol, status=event['disposition'])
                records.append(record)
                by_id[identity] = record
            elif event['kind'] in ('FIRST_ESCAPE','FIRST_RETURN','WAITING_RANGE_REPLACED',
                                   'EXTERIOR_BALANCE_REPLACED_ESCAPED_REFERENCE'):
                record = by_id[identity]
                record.setdefault('transitions', []).append(event)
                record['status'] = event.get('disposition', event['kind'])
        if result.observation is not None:
            p = result.observation
            by_id[p['range_identity']]['observation'] = p
            observations.append(p)
    if state.active is not None:
        by_id[state.active.identity]['status'] = ('ESCAPED_RETURN_RIGHT_CENSORED'
            if state.active.escaped_at is not None else 'WAITING_ESCAPE_RIGHT_CENSORED')
    return dict(symbol=symbol,hour_rows=n,records=records,observations=observations,
        event_counts=dict(counts),candidate_count=len(records),
        max_recent_price_count=5,max_retained_turns=4,continuous_ancestry=True)


def touch(p, b):
    """An unknown open gap is never assumed filled at the planned barrier."""
    entry, stop, target = map(D, (p['entry_reference'],p['stop_price'],p['target_price']))
    sign = D(1 if p['side']=='long' else -1)
    if sign*(b['open']-stop) <= 0 or sign*(b['open']-target) >= 0:
        return dict(state='OPEN_GAP_UNKNOWN',exit_close=b['close_time'],gross_bp=None,stress_bp=None,gross_r=None)
    sl = b['low'] <= stop if sign>0 else b['high'] >= stop
    tp = b['high'] >= target if sign>0 else b['low'] <= target
    if sl and tp:
        return dict(state='SAME_MINUTE_BOTH_UNKNOWN',exit_close=b['close_time'],gross_bp=None,stress_bp=None,gross_r=None)
    price = stop if sl else target if tp else b['close'] if b['close_time']==p['source_returned_at']+DAY else None
    if price is None:
        return None
    gross = sign*(price-entry)/entry*10000
    risk = sign*(entry-stop)
    return dict(state='STOP_FIRST' if sl else 'TARGET_FIRST' if tp else 'HORIZON_MARK',
        exit_close=b['close_time'],gross_bp=str(gross),stress_bp=str(gross-D(10)),
        gross_r=str(sign*(price-entry)/risk))


def evaluate(observations, stream):
    scheduled = defaultdict(list)
    for p in observations:
        if p['runtime_authority'] != 'NONE' or p['executable'] or p['source_timeframe'] != '1h':
            raise ValueError('price_observation_only')
        scheduled[p['source_returned_at']].append(p)
    active = {}
    paths = {}
    activated = set()
    peak_active = 0
    previous = None
    for b in stream:
        at = b['close_time']
        if previous is not None and at-previous != MINUTE:
            raise ValueError('forward_minute_gap')
        previous = at
        for identity, p in tuple(active.items()):
            if at <= p['source_returned_at'] or at > p['source_returned_at']+DAY:
                raise ValueError('path_clock')
            result = touch(p,b)
            if result is not None:
                paths[identity] = result
                del active[identity]
        # Activate only AFTER evaluating this minute: never use return-hour
        # prices as post-entry evidence, even if its wick hit the new stop.
        for p in scheduled.get(at, ()):
            identity = p['observation_id']
            if identity in activated:
                raise ValueError('duplicate_observation')
            activated.add(identity)
            active[identity] = p
        peak_active = max(peak_active,len(active))
    if len(activated) != len(observations):
        raise ValueError('observation_clock_missing_in_minute_tape')
    for identity in active:
        paths[identity] = dict(state='RIGHT_CENSORED',exit_close=None,gross_bp=None,stress_bp=None,gross_r=None)
    if len(paths) != len(observations):
        raise ValueError('whole_observation_paths')
    return paths, peak_active


def summary(records, observations, paths):
    groups = defaultdict(list)
    for p in observations:
        month = datetime.fromtimestamp(p['source_returned_at']/1000,timezone.utc).strftime('%Y-%m')
        for key in ('ALL', p['side'], month+':'+p['side']):
            groups[key].append(paths[p['observation_id']])
    result = {}
    for key, items in sorted(groups.items()):
        known = [p for p in items if p['gross_bp'] is not None]
        result[key] = dict(observations=len(items),known_paths=len(known),unknown_paths=len(items)-len(known),
            path_counts=dict(Counter(p['state'] for p in items)),
            mean_gross_bp=fmean(float(p['gross_bp']) for p in known) if known else None,
            mean_stress_bp=fmean(float(p['stress_bp']) for p in known) if known else None,
            mean_gross_r=fmean(float(p['gross_r']) for p in known) if known else None)
    return dict(candidate_count=len(records),candidate_dispositions=dict(Counter(r['disposition'] for r in records)),
        final_range_statuses=dict(Counter(r['status'] for r in records)),groups=result)


def main():
    ap = argparse.ArgumentParser()
    for name in ('root','download','contract','output'):
        ap.add_argument('--'+name,type=Path,required=True)
    ap.add_argument('--exterior-acceptance',action='store_true')
    a = ap.parse_args()
    if a.root.resolve()!=Path('/mnt/SlotEng/Project/trading') or a.output.resolve().parent!=Path('/tmp/successor_impulse_origin_20261010'):
        raise ValueError('cold_paths')
    if a.output.exists():
        raise ValueError('immutable_output_exists')
    if sha(a.download)!=DOWNLOAD_SHA:
        raise ValueError('download_pin')
    download = json.loads(a.download.read_bytes())
    if download['state']!='COMPLETE' or download['symbols']!=list(SYMBOLS) or download['months']!=list(MONTHS):
        raise ValueError('whole_fixed_scope')
    native = a.root/'research_lab/cpc_successor_v1/entry_window_v2.py'
    if sha(native)!=NATIVE_SHA:
        raise ValueError('native_drift')
    model=observer
    if a.exterior_acceptance:
        from research_lab.cpc_successor_v1 import hourly_auction_acceptance_v2 as model
    pinned = {str(p):sha(p) for p in (Path(__file__),Path(observer.__file__),Path(observer.core.__file__),Path(model.__file__),a.contract)}
    a.output.mkdir()
    all_records, all_obs, all_paths, completed = [], [], {}, []
    for symbol in SYMBOLS:
        print(json.dumps(dict(symbol=symbol,phase='DISCOVERY_STREAM')),flush=True)
        source = collect(symbol,hours(minutes(a.root,symbol,download)),owner_model=model)
        if source['hour_rows'] != 8760:
            raise ValueError('whole_year_hours')
        print(json.dumps(dict(symbol=symbol,phase='FORWARD_MINUTE_STREAM',
            candidates=source['candidate_count'],observations=len(source['observations']))),flush=True)
        paths, peak = evaluate(source['observations'],minutes(a.root,symbol,download))
        source['paths'] = paths
        source['peak_pending_paths'] = peak
        source['summary'] = summary(source['records'],source['observations'],paths)
        output = a.output/(symbol+'.json')
        with output.open('x',encoding='utf-8') as f:
            json.dump(source,f,sort_keys=True,separators=(',',':'))
        completed.append(dict(symbol=symbol,sha256=sha(output),hour_rows=source['hour_rows']))
        all_records.extend(source['records']);all_obs.extend(source['observations']);all_paths.update(paths)
        print(json.dumps(dict(symbol=symbol,phase='COMPLETE',summary=source['summary']['groups'].get('ALL',{}))),flush=True)
    if sha(native)!=NATIVE_SHA or any(sha(Path(p))!=digest for p,digest in pinned.items()):
        raise ValueError('code_changed_during_cohort')
    manifest = dict(results=completed,summary=summary(all_records,all_obs,all_paths),source_hashes=pinned,
        download_sha256=DOWNLOAD_SHA,native_sha256=NATIVE_SHA,all_symbols_complete=True,
        hourly_rows=87600,minute_rows_per_pass=5256000,passes=2,exchange_requests=0,financial_writes=0,
        runtime_authority='NONE',economic_validation=False,portfolio_simulated=False,
        availability='HISTORICAL_CLOSE_ASSUMPTION_NOT_RECEIPT_OR_FILL',
        prior_inspected_dataset=True,unseen_validation=False,observer_model=model.VERSION)
    with (a.output/'manifest.json').open('x',encoding='utf-8') as f:
        json.dump(manifest,f,sort_keys=True,indent=2)
    print(json.dumps(dict(state='COMPLETE',summary=manifest['summary'])),flush=True)


if __name__=='__main__':main()
