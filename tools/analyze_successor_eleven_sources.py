"""Original pre-entry source facts for eleven closures; no fitted trade gate."""
import argparse
import base64
from collections import Counter
from datetime import datetime
from decimal import Decimal as D
import gzip
import hashlib
import io
import json
from pathlib import Path
from statistics import median
from tools.analyze_successor_impulse_origin import measure as origin_measure
from tools.analyze_successor_native_source_shape import measure as shape_measure
from research_lab.cpc_successor_v1.entry_displacement_v3 import measure_displacement

def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()

def measure(source):
    event=source['original_pattern_event'];archive=event['aggressor_flow_evidence'];native=source['original_native_result']
    cash=source['cash'];signal=source['signal'];side=cash['side'];sign=D(1 if side=='long' else -1)
    if hashlib.sha256(canonical(event)).hexdigest()!=source['record_sha256']:raise ValueError('event_checksum')
    if native!=event['results'][side]:raise ValueError('native_event_mismatch')
    if archive['price_evidence_id']!=signal['source_evidence_id']:raise ValueError('source_identity')
    with gzip.GzipFile(fileobj=io.BytesIO(base64.b64decode(archive['gzip_base64'],validate=True))) as stream:
        raw=stream.read(262145)
    if len(raw)>262144 or len(raw)!=archive['raw_bytes'] or hashlib.sha256(raw).hexdigest()!=archive['raw_sha256']:
        raise ValueError('archive_checksum_or_bound')
    body=json.loads(raw);receipts=body['work']['receipts'];prices=body['work']['source']['bars'];at=body['as_of_ms']
    if not at<=event['recorded_at_ms']<=int(datetime.fromisoformat(cash['opened_at']).timestamp()*1000):raise ValueError('future_source')
    if len(receipts)!=24 or len(prices)!=24:raise ValueError('declared_original_window')
    by_clock={b['close_time']:b for b in receipts}
    if len(by_clock)!=24:raise ValueError('duplicate_original_receipt')
    for b in prices:
        r=by_clock[b['close_time']]
        if r['received_at_ms']>at or any(D(str(r[k]))!=D(str(b[k])) for k in ('open','high','low','close')):
            raise ValueError('original_price_projection_conflict')
    bars=[by_clock[b['close_time']] for b in prices]
    if bars[-1]['close_time']!=signal['close_time'] or native['as_of_ms']>at:raise ValueError('source_clock')
    adapted=dict(candidate=source['candidate'],symbol=cash['symbol'],side=side,outcome=cash['outcome'],
        net=cash['net_pnl_usdt'],pattern=native,causal_pre_bars=bars,conflicting_close_times=[],
        cohort='DECLARED_ORIGINAL_CLOSED_SOURCE_COHORT_NOT_ALL_BIRTHS')
    origin=origin_measure(adapted)['origin'];shape=shape_measure(adapted,12)
    base=[b for b in bars if b['close_time']<=native['decision_time']][-12:]
    displacement=measure_displacement(side=side,entry=native['signal_reference'],frozen_level=native['frozen_breakout_level'],
        base_bars=base,base_close_time=native['decision_time'],signal_close_time=native['signal_close_time'],as_of_ms=at)
    if displacement['quality']!='OBSERVED':raise ValueError('independent_displacement_unavailable')
    flows=source['flow_evidence']['bars'][-3:]
    flow=None
    if len(flows)==3 and all(b['quality']=='OK' for b in flows):
        quote=sum((D(b['values']['quote_volume']) for b in flows),D(0))
        if quote>0:flow=str(sign*sum((D(b['values']['signed_quote_delta']) for b in flows),D(0))/quote)
    return dict(candidate=source['candidate'],symbol=cash['symbol'],outcome=cash['outcome'],net=cash['net_pnl_usdt'],
        side=side,source_close=signal['close_time'],route=native['route'],
        native_cross_age_bars=(native['signal_close_time']-native['first_breakout_close_time'])//300000,
        retained_original_receipts=24,unknown_history_before_retained_prefix=True,
        original_archive_conflicts=False,external_receipt_variant_conflicts_not_audited=True,
        origin=origin,shape=shape,independent_displacement=displacement,
        source_risk_geometry_fraction=native['entry_extension_r'],
        three_bar_directional_quote_fraction=flow,remaining_room_r=native['remaining_target_space_r'])

def analyze(source,expected=11):
    if expected not in (11,12):raise ValueError('declared_frozen_population')
    if source['expected']!=expected or source['matched']!=expected or source['missing'] or len(source['rows'])!=expected:
        raise ValueError('complete_declared_population_required')
    if len({r['candidate'] for r in source['rows']})!=expected:raise ValueError('duplicate_candidate')
    rows=[measure(r) for r in source['rows']];groups=[]
    for outcome in ('stop','profit_lock','tp1'):
        chosen=[r for r in rows if r['outcome']==outcome]
        values=[D(r['independent_displacement']['displacement_pct_of_level']) for r in chosen]
        ages=[r['origin'].get('bars_since_first_cross') for r in chosen]
        ages=[v for v in ages if v is not None]
        groups.append(dict(outcome=outcome,count=len(chosen),net=str(sum((D(r['net']) for r in chosen),D(0))),
            native_routes=dict(Counter(r['route'] for r in chosen)),native_first_crosses=sum(r['native_cross_age_bars']==0 for r in chosen),
            origin_statuses=dict(Counter(r['origin']['status'] for r in chosen)),
            median_observed_leg_cross_age_bars=median(ages) if ages else None,
            median_local_level_displacement_pct=str(median(values)) if values else None,
            aligned_three_bar_flow=sum(D(r['three_bar_directional_quote_fraction'])>0 for r in chosen if r['three_bar_directional_quote_fraction'] is not None)))
    return dict(rows=rows,groups=groups,measured=expected,threshold_search=False,economic_validation=False,
        causality_of_losses_proved=False,full_birth_cohort_included=False,full_pre_entry_history_observed=False,
        runtime_authority='NONE',financial_writes=0,exchange_requests=0)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--source',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--expected-count',type=int,default=11)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('immutable_output')
    raw=args.source.read_bytes();result=analyze(json.loads(raw),args.expected_count);result['source_sha256']=hashlib.sha256(raw).hexdigest()
    result['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with args.output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps(result['groups']))

if __name__=='__main__':main()
