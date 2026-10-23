"""Original same-clock/side/1h-direction controls, before future outcomes.

Controls are a price-rule benchmark, NOT market-admitted alternative trades.
No source/cost/barrier cap is relaxed live. Reads existing cold index/pointers.
"""
import argparse,hashlib,json,sqlite3,sys
from decimal import Decimal as D
from pathlib import Path
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
import research_lab.cpc_successor_v1
research_lab.cpc_successor_v1.__path__=[str(STAGE/'research_lab/cpc_successor_v1'),*research_lab.cpc_successor_v1.__path__]
from tools.capture_successor_short_cluster_sources import record
from tools.replay_successor_six_clock_price_owners import decode

ELIGIBLE={'WAIT_BREAKOUT','WAIT_RETEST','WAIT_GEOMETRY','INVALIDATED','ENTRY_WINDOW_OBSERVED'}


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists() or a.output.resolve().parent!=STAGE:raise ValueError('new_stage_output')
    names=['successor_first_reload_hour_cohort_20261015_v1.json','successor_first_reload_hour_index_20261015_v1.json']
    raw=[(STAGE/n).read_bytes() for n in names];cohort,index=map(json.loads,raw)
    if hashlib.sha256(raw[0]).hexdigest()!='f3bcff8ff104fab0710029771b1a2b56838f2d4fe85ee494f509b4a8b6b44b81':raise ValueError('frozen_hour')
    database=Path(index['database'])
    if database.resolve().parent!=STAGE or hashlib.sha256(database.read_bytes()).hexdigest()!=index['database_sha256']:raise ValueError('index_hash')
    selected={(r['symbol'],r['side'],r['close_time']) for r in cohort['rows']}
    original_native={(r['symbol'],r['side'],r['close_time']):r['native'] for r in cohort['rows']}
    strata={(r['close_time'],r['side'],r['native']['regime_context']['direction']) for r in cohort['rows']}
    if len(selected)!=33:raise ValueError('whole_source_33')
    policy_raw=(ROOT/'research_lab/config/cpc_successor_entry_window_v2.json').read_bytes()
    if hashlib.sha256(policy_raw).hexdigest()!='5567657975b32079730088fe1fa197fbf97dc74dbddfcf65c546d59c75a8362c':raise ValueError('original_policy')
    policy=json.loads(policy_raw);target_r=D(str(policy['gross_target_r']))
    cases=[];pointer_bytes=0;source_count=0
    with sqlite3.connect(database.as_uri()+'?mode=ro',uri=True) as db:
        db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
        events=list(db.execute('SELECT payload,pointer FROM patterns ORDER BY close_time,symbol'))
        for payload,pointer_raw in events:
            event=json.loads(payload);arms=[]
            for side,native in event['results'].items():
                if side not in ('long','short') or native.get('status') not in ELIGIBLE:continue
                key=(event['close_time'],side,(native.get('regime_context') or {}).get('direction'))
                if key in strata:arms.append((side,native,key))
            if not arms:continue
            pointer=json.loads(pointer_raw);path=Path(pointer['path']).resolve()
            if not path.is_relative_to(ROOT/'data_lake/cpc_successor/entry_v2_coverage') or not 0<pointer['bytes']<=1000000:raise ValueError('pointer_scope')
            with path.open('rb') as f:f.seek(pointer['offset']);line=f.read(pointer['bytes'])
            original,claimed=record(line);pointer_bytes+=len(line)
            if claimed!=pointer['record_sha256'] or original['results']!=event['results']:raise ValueError('original_identity')
            at,receipts=decode(dict(archive=original['aggressor_flow_evidence'],evaluated_at_ms=original['evaluated_at_ms'],
                recorded_at_ms=original['recorded_at_ms'],symbol=event['symbol'],close_time=event['close_time']))
            observations=list(db.execute('SELECT payload FROM receipts WHERE symbol=? AND close_time>? ORDER BY close_time,record_hash LIMIT 1001',
                (event['symbol'],event['close_time'])))
            if len(observations)>1000:raise ValueError('future_observation_bound')
            future={};conflicts=[]
            for (raw_bar,) in observations:
                bar=json.loads(raw_bar);t=bar['close_time'];projection={k:bar[k] for k in ('open','high','low','close','close_time')}
                if t in future and any(D(str(future[t][k]))!=D(str(bar[k])) for k in ('open','high','low','close')):conflicts.append(t)
                elif t not in future:future[t]=projection
            for side,native,key in arms:
                if any(r['received_at_ms']>native['as_of_ms'] for r in receipts):raise ValueError('future_source_input')
                chosen=(event['symbol'],side,event['close_time']) in selected
                if (native['status']=='ENTRY_WINDOW_OBSERVED')!=chosen:raise ValueError('native_membership_mismatch')
                if chosen and native!=original_native[(event['symbol'],side,event['close_time'])]:raise ValueError('complete_native_result_parity')
                sign=D(1 if side=='long' else -1);entry=D(str(receipts[-1]['close']))
                stop=min(D(str(r['low'])) for r in receipts[-3:]) if side=='long' else max(D(str(r['high'])) for r in receipts[-3:])
                risk=sign*(entry-stop)
                target=D(str(native['target_price'])) if chosen else entry+sign*target_r*risk
                if chosen and (D(str(native['stop_price']))!=stop or D(str(native['signal_reference']))!=entry):raise ValueError('native_geometry_parity')
                cases.append(dict(symbol=event['symbol'],side=side,close_time=event['close_time'],stratum=list(key),
                    source_selected=chosen,original_status=native['status'],original_reason_codes=native['reason_codes'],
                    original_asof_ms=native['as_of_ms'],pointer=pointer,prefix_received_at_max=max(r['received_at_ms'] for r in receipts),
                    last_three_original_bars=receipts[-3:],
                    proposal=dict(entry_reference=str(entry),stop_price=str(stop),risk_distance=str(risk),
                        target_price=str(target),original_close_time=event['close_time']),
                    positive_stop_geometry=risk>0,future_bars=[future[t] for t in sorted(future)],future_conflicting_clocks=sorted(set(conflicts))))
                source_count+=chosen
        db.rollback()
    if source_count!=33 or len(cases)>4096 or pointer_bytes>64*1024**2:raise ValueError('complete_bounded_control_capture')
    out=dict(rows=cases,source_selected=source_count,strata=[list(k) for k in sorted(strata)],
        whole_original_source_windows=True,matching='ORIGINAL_CLOSE_SIDE_1H_DIRECTION',
        control_eligibility='ORIGINAL_CONTEXT_AND_QUOTE_VOLUME_PASS_NOT_NATIVE_ENTRY',
        controls_are_market_admitted=False,regime_matching_is_not_a_new_entry_gate=True,
        original_policy_sha256=hashlib.sha256(policy_raw).hexdigest(),
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        input_sha256={n:hashlib.sha256(b).hexdigest() for n,b in zip(names,raw)},
        exact_pointer_bytes_read=pointer_bytes,raw_stream_rescanned=False,
        financial_writes=0,exchange_requests=0,runtime_authority='NONE')
    serialized=json.dumps(out,sort_keys=True,indent=2)
    if len(serialized.encode())>32*1024**2:raise ValueError('cold_output_bound')
    with a.output.open('x',encoding='utf-8') as f:f.write(serialized)
    print(json.dumps(dict(rows=len(cases),native=source_count,strata=len(strata),pointer_bytes=pointer_bytes)))


if __name__=='__main__':main()
