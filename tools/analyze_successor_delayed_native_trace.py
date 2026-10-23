"""Exact original decisions and discarded reference geometry, not a trade veto."""
import argparse
import base64
from decimal import Decimal as D
import gzip
import hashlib
import io
import json
from pathlib import Path
from research_lab.cpc_successor_v1.entry_window_contract_v3 import reference_coverage

FIVE=300000

def canonical(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()

def decode(item):
    event=item['event']
    if hashlib.sha256(canonical(event)).hexdigest()!=item['record_sha256']:raise ValueError('event_hash')
    native=event['results']['long'];archive=event['aggressor_flow_evidence']
    with gzip.GzipFile(fileobj=io.BytesIO(base64.b64decode(archive['gzip_base64'],validate=True))) as stream:
        raw=stream.read(262145)
    if len(raw)>262144 or len(raw)!=archive['raw_bytes'] or hashlib.sha256(raw).hexdigest()!=archive['raw_sha256']:
        raise ValueError('archive_hash_or_bound')
    body=json.loads(raw);bars=body['work']['source']['bars'];at=body['as_of_ms']
    if not native['as_of_ms']<=at<=event['recorded_at_ms']:raise ValueError('source_visibility')
    if len(bars)!=24 or bars[-1]['close_time']!=event['close_time']:raise ValueError('original_window')
    base=[b for b in bars if b['close_time']<=native['decision_time']][-12:]
    if len(base)!=12 or base[-1]['close_time']!=native['decision_time']:raise ValueError('original_base_missing')
    if max(D(str(b['high'])) for b in base)!=D(str(native['frozen_breakout_level'])):raise ValueError('level_identity')
    return native,bars

def analyze(source):
    if source['missing'] or source['matched']!=source['expected']:raise ValueError('complete_trace_required')
    events={}
    for item in source['rows']:
        e=item['event'];key=(e['symbol'],e['close_time'])
        if key in events:raise ValueError('duplicate_trace')
        n,bars=decode(item);events[key]=(n,bars)
    expected={(w['symbol'],t) for w in source['requests'] for t in range(w['first'],w['last']+1,FIVE)}
    if set(events)!=expected:raise ValueError('trace_population')
    rows=[]
    for request in source['requests']:
        symbol=request['symbol'];times=list(range(request['first'],request['last']+1,FIVE))
        natives=[events[(symbol,t)][0] for t in times];final,bars=events[(symbol,request['last'])]
        if final['status']!='ENTRY_WINDOW_OBSERVED':raise ValueError('actual_entry_source_required')
        entry=D(str(final['signal_reference']));risk=entry-D(str(final['stop_price']))
        if risk<=0:raise ValueError('original_risk')
        transitions=[]
        for left,right in zip(natives,natives[1:]):
            if left['decision_time']==right['decision_time']:continue
            old,new=D(str(left['frozen_breakout_level'])),D(str(right['frozen_breakout_level']))
            required=list(range(left['decision_time']+FIVE,request['last']+1,FIVE))
            visible=[b for b in bars if b['close_time'] in required]
            if [b['close_time'] for b in visible]!=required:raise ValueError('old_reference_lifecycle_window_missing')
            breaches=[b['close_time'] for b in visible if D(str(b['close']))>old]
            touches=[b['close_time'] for b in visible if D(str(b['high']))>=old]
            ahead=old>entry
            transitions.append(dict(old_context=left['decision_time'],new_context=right['decision_time'],
                old_level=str(old),new_level=str(new),level_lowered=new<old,
                closed_breaches_since_old_context=breaches,wick_reaches_since_old_context=touches,
                old_boundary_ahead_of_actual_entry=ahead,
                distance_to_old_boundary_r=str((old-entry)/risk) if ahead else None,
                emitted_legacy_room_r=final['remaining_target_space_r'],
                source_target_beyond_old_boundary=D(str(final['target_price']))>old if ahead else None,
                causality_of_stop_proved=False,unbroken_old_level=not breaches))
        rows.append(dict(candidate=request['candidate'],symbol=symbol,outcome=request['outcome'],
            observed_price_leg_cross=request['observed_price_leg_cross'],actual_native_source_close=request['last'],
            source_delay_from_observed_price_cross_ms=request['last']-request['observed_price_leg_cross'],
            original_status_sequence=[dict(close=t,status=n['status'],reasons=n['reason_codes'],
                context=n['decision_time'],level=n['frozen_breakout_level']) for t,n in zip(times,natives)],
            context_transitions=transitions,earlier_admission_or_profitability_proved=False))
        rows[-1]['corrected_reference_evidence']=reference_coverage(final,
            [n for n in natives if n['decision_time']<final['decision_time']],final['as_of_ms'])
    return dict(rows=rows,trace_decisions=len(events),selected_actual_sources=len(rows),
        source_reference_discontinuity_observed=True,not_an_http_latency_measurement=True,
        threshold_search=False,economic_cure=False,financial_writes=0,exchange_requests=0,runtime_authority='NONE')

def main():
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    if args.output.exists():raise ValueError('immutable_output')
    raw=args.source.read_bytes();out=analyze(json.loads(raw));out['source_sha256']=hashlib.sha256(raw).hexdigest()
    out['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with args.output.open('x',encoding='utf-8') as stream:json.dump(out,stream,sort_keys=True,indent=2)
    print(json.dumps([dict(symbol=r['symbol'],delay_ms=r['source_delay_from_observed_price_cross_ms'],transitions=r['context_transitions']) for r in out['rows']]))

if __name__=='__main__':main()
