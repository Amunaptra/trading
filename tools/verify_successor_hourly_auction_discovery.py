"""Independent full-history oracle for all hourly candidates/ownership/events.

Uses brute-force forming-close slices, not observer extrema/state machinery.
Does not claim independent path execution or economic qualification.
"""
from collections import Counter
from dataclasses import asdict
from decimal import Decimal as D
import argparse
import json
from pathlib import Path
from collections import defaultdict
from tools.analyze_successor_hourly_auction_cohort import minutes,hours,DOWNLOAD_SHA,NATIVE_SHA
from tools.download_successor_minute_archives import SYMBOLS,sha
from research_lab.cpc_successor_v1.hourly_failed_auction_v1 import VERSION,digest


def minute_path_oracle(observations,stream,results):
    """Yield original rows while independently resolving every own-price path."""
    scheduled=defaultdict(list);pending={};seen=set()
    for p in observations:scheduled[p['source_returned_at']].append(p)
    for b in stream:
        at=b['close_time']
        for identity,p in tuple(pending.items()):
            side=p['side'];entry=D(p['entry_reference']);stop=D(p['stop_price']);target=D(p['target_price'])
            sign=D(1 if side=='long' else -1)
            gap=(b['open']<=stop or b['open']>=target) if side=='long' else (b['open']>=stop or b['open']<=target)
            sl=b['low']<=stop if side=='long' else b['high']>=stop
            tp=b['high']>=target if side=='long' else b['low']<=target
            horizon=at==p['source_returned_at']+86400000
            if gap or (sl and tp):
                result=dict(state='OPEN_GAP_UNKNOWN' if gap else 'SAME_MINUTE_BOTH_UNKNOWN',exit_close=at,
                    gross_bp=None,stress_bp=None,gross_r=None)
            elif sl or tp or horizon:
                price=stop if sl else target if tp else b['close']
                gross=sign*(price-entry)/entry*10000
                result=dict(state='STOP_FIRST' if sl else 'TARGET_FIRST' if tp else 'HORIZON_MARK',exit_close=at,
                    gross_bp=str(gross),stress_bp=str(gross-D(10)),gross_r=str(sign*(price-entry)/D(p['risk_distance'])))
            else:
                if at>p['source_returned_at']+86400000:raise ValueError('oracle_missed_horizon')
                continue
            results[identity]=result;del pending[identity]
        for p in scheduled.get(at,()):
            identity=p['observation_id']
            if identity in seen:raise ValueError('oracle_duplicate_observation')
            pending[identity]=p;seen.add(identity)
        yield b
    if len(seen)!=len(observations):raise ValueError('oracle_missing_source_clock')
    for identity in pending:
        results[identity]=dict(state='RIGHT_CENSORED',exit_close=None,gross_bp=None,stress_bp=None,gross_r=None)


def reference(symbol,bars,*,exterior_acceptance=False):
    # Source contract canonicalizes OHLC to binary floats before hashing.
    # Preserve that type (integer synthetic OHLC must not hash as integers).
    bars=[dict(b, **{k:float(b[k]) for k in ('open','high','low','close')}) for b in bars]
    turns=[];active=None;records=[];by_id={};counts=Counter();observations=[]
    positions={b['close_time']:i for i,b in enumerate(bars)}
    def event(kind):counts[kind]+=1
    for i,b in enumerate(bars):
        at=b['close_time'];c=b['close']
        if active is not None:
            record=by_id[active['identity']]
            if active['escape_at'] is None:
                side='up' if c>active['upper'] else 'down' if c<active['lower'] else None
                if side:
                    active.update(side=side,escape_at=at,peak=b['high'] if side=='up' else b['low'])
                    event('FIRST_ESCAPE')
                    record.setdefault('transitions',[]).append(dict(kind='FIRST_ESCAPE',range_identity=active['identity'],at=at,side=side))
                    record['status']='FIRST_ESCAPE'
            else:
                up=active['side']=='up'
                active['peak']=max(active['peak'],b['high']) if up else min(active['peak'],b['low'])
                outside=c>active['upper'] if up else c<active['lower']
                if not outside:
                    inside=active['lower']<=c<=active['upper']
                    ahead=D(str(c))>D(active['center']) if up else D(str(c))<D(active['center'])
                    phase='PASSED_RANGE_WITHOUT_INSIDE_RETURN_NO_ENTRY' if not inside else 'CENTER_ALREADY_PASSED_NO_ENTRY' if not ahead else 'FIRST_INSIDE_RETURN_PRICE_OBSERVATION'
                    event('FIRST_RETURN')
                    record.setdefault('transitions',[]).append(dict(kind='FIRST_RETURN',range_identity=active['identity'],at=at,disposition=phase))
                    record['status']=phase
                    if inside and ahead:
                        sign=D(-1 if up else 1);e=D(str(c));stop=D(str(active['peak']));target=D(active['center']);risk=sign*(e-stop)
                        p=dict(schema_version='SuccessorClosed1hFailedAuctionPriceObservationV1',source_version=VERSION,
                            symbol=symbol,side='short' if up else 'long',source_timeframe='1h',range_identity=active['identity'],
                            source_formed_at=active['formed_at'],source_escaped_at=active['escape_at'],source_returned_at=at,
                            source_as_of_ms=at,range_upper=str(active['upper']),range_lower=str(active['lower']),range_center=active['center'],
                            entry_reference=str(e),stop_price=str(stop),target_price=str(target),risk_distance=str(risk),
                            gross_target_r=str(sign*(target-e)/risk),target_mode='FROZEN_RANGE_INTERIOR_NOT_2R',
                            runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False,executable=False,
                            orders_enabled=False,economic_validation=False,clock_basis='CLOSED1H_SOURCE_PRICE_OBSERVATION_NOT_EXECUTABLE_RECEIPT_OR_FILL')
                        p['price_evidence_id']=digest(p)
                        p['observation_id']=digest([VERSION,symbol,p['side'],active['identity'],active['escape_at'],at])
                        record['observation']=p;observations.append(p)
                    active=None
        changed=False
        if i>=4:
            window=bars[i-4:i+1];pivot=window[2]
            high=all(pivot['high']>x['high'] for j,x in enumerate(window) if j!=2)
            low=all(pivot['low']<x['low'] for j,x in enumerate(window) if j!=2)
            if high and low:
                turns=[];event('AMBIGUOUS_PIVOT_ANCESTRY_RESET')
            elif high or low:
                turn=dict(kind='HIGH' if high else 'LOW',price=pivot['high'] if high else pivot['low'],pivot_at=pivot['close_time'],confirmed_at=at)
                if turns and turns[-1]['kind']==turn['kind']:
                    extreme=turn['price']>turns[-1]['price'] if high else turn['price']<turns[-1]['price']
                    if extreme:turns[-1]=turn;changed=True
                else:
                    turns=(turns+[turn])[-4:];changed=True
        if not changed or len(turns)!=4:continue
        highs=[t['price'] for t in turns if t['kind']=='HIGH'];lows=[t['price'] for t in turns if t['kind']=='LOW']
        if highs[1]>highs[0] or lows[1]<lows[0]:continue
        upper,lower=max(highs),min(lows);center=str((D(str(upper))+D(str(lower)))/2)
        forming=bars[positions[turns[0]['pivot_at']]:i+1]
        minimum=min(x['close'] for x in forming);maximum=max(x['close'] for x in forming)
        identity=digest(dict(version=VERSION,symbol=symbol,source_timeframe='1h',turns=turns,
            formed_at=at,upper=upper,lower=lower,center=center))
        record=dict(kind='RANGE_CANDIDATE',range_identity=identity,at=at,turns=list(turns),
            forming_min_close=minimum,forming_max_close=maximum,upper=upper,lower=lower,symbol=symbol)
        retired=None
        if (exterior_acceptance and active is not None and active['escape_at'] is not None
                and turns[0]['pivot_at']>active['escape_at']
                and ((active['side']=='up' and lower>active['upper']) or
                     (active['side']=='down' and upper<active['lower']))
                and lower<upper and minimum>=lower and maximum<=upper):
            retired=active['identity']
            terminal=dict(kind='EXTERIOR_BALANCE_REPLACED_ESCAPED_REFERENCE',
                range_identity=retired,replacement=identity,at=at,escaped_at=active['escape_at'],
                escape_side=active['side'],new_first_pivot_at=turns[0]['pivot_at'],
                old_upper=active['upper'],old_lower=active['lower'],new_upper=upper,new_lower=lower,
                observed_rule='FOUR_POST_ESCAPE_TURNS_IN_STRICTLY_EXTERIOR_CONFIRMED_BALANCE',
                economic_acceptance_proved=False,runtime_authority='NONE',execution_authority='NONE')
            old=by_id[retired];old.setdefault('transitions',[]).append(terminal)
            old['status']=terminal['kind'];event(terminal['kind']);active=None
            record['replaces_exterior_reference']=retired
        if lower>=upper:disposition='INVERTED_RANGE'
        elif minimum<lower or maximum>upper:disposition='FORMING_CLOSED_BREACH'
        elif active is not None and active['escape_at'] is not None:
            disposition='SUPPRESSED_ESCAPED_OWNER';record['owner']=active['identity']
        else:
            disposition='OWNED_VALID_BIRTH'
            if active is not None:
                old=by_id[active['identity']];event('WAITING_RANGE_REPLACED')
                old.setdefault('transitions',[]).append(dict(kind='WAITING_RANGE_REPLACED',range_identity=active['identity'],at=at,replacement=identity))
                old['status']='WAITING_RANGE_REPLACED'
            active=dict(identity=identity,formed_at=at,upper=upper,lower=lower,center=center,escape_at=None)
        record.update(disposition=disposition,status=disposition)
        records.append(record);by_id[identity]=record;event('RANGE_CANDIDATE')
    if active is not None:
        by_id[active['identity']]['status']='ESCAPED_RETURN_RIGHT_CENSORED' if active['escape_at'] is not None else 'WAITING_ESCAPE_RIGHT_CENSORED'
    return dict(records=records,observations=observations,event_counts=dict(counts))


def main():
    p=argparse.ArgumentParser()
    for k in ('root','download','cohort','output'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--exterior-acceptance',action='store_true')
    a=p.parse_args()
    if a.root.resolve()!=Path('/mnt/SlotEng/Project/trading') or a.output.resolve().parent!=Path('/tmp/successor_impulse_origin_20261010') or a.output.exists():
        raise ValueError('cold_immutable_paths')
    if sha(a.download)!=DOWNLOAD_SHA or sha(a.root/'research_lab/cpc_successor_v1/entry_window_v2.py')!=NATIVE_SHA:
        raise ValueError('source_pin')
    manifest=json.loads((a.cohort/'manifest.json').read_bytes())
    if not manifest['all_symbols_complete'] or [r['symbol'] for r in manifest['results']]!=list(SYMBOLS):
        raise ValueError('whole_scope')
    download=json.loads(a.download.read_bytes());proof=[]
    for result in manifest['results']:
        symbol=result['symbol'];source=a.cohort/(symbol+'.json')
        if sha(source)!=result['sha256']:raise ValueError('cohort_pin')
        actual=json.loads(source.read_bytes());paths={}
        bars=list(hours(minute_path_oracle(actual['observations'],minutes(a.root,symbol,download),paths)))
        oracle=reference(symbol,bars,exterior_acceptance=a.exterior_acceptance)
        for field in ('records','observations','event_counts'):
            if oracle[field]!=actual[field]:raise ValueError(symbol+':'+field+':independent_discovery_mismatch')
        if paths!=actual['paths']:raise ValueError(symbol+':independent_raw_minute_paths_mismatch')
        proof.append(dict(symbol=symbol,hours=len(bars),candidates=len(oracle['records']),observations=len(oracle['observations']),
            full_records_events_observations_exact=True,full_minute_paths_payoffs_exact=True))
        print(json.dumps(proof[-1]),flush=True)
    out=dict(symbols=proof,all87600_hours_exact=True,all_candidate_ownership_events_exact=True,
        all_observation_geometry_and_identity_exact=True,independent_raw_minute_price_paths_verified=True,
        actual_receipt_or_execution_verified=False,
        source_sha256=sha(Path(__file__)),cohort_manifest_sha256=sha(a.cohort/'manifest.json'),
        runtime_authority='NONE',economic_validation=False)
    with a.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)


if __name__=='__main__':main()
