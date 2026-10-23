"""Replay bounded original inputs and separate source/plan/fill geometry.

No venue IO, ranking, policy or threshold changes. Historical order receipts
are not a current exchange protection audit.
"""
import argparse
import base64
from datetime import datetime
from decimal import Decimal as D
import gzip
import hashlib
import io
import json
from pathlib import Path

from research_lab.cpc_successor_v1.aggressor_flow_observations_v2 import replay_work_archive
from tools.analyze_successor_fresh_price_response import measure


def verify(packet, source, snapshot):
    originals={r['candidate']:r for r in source['rows']}
    cash={r['successor_candidate_id']:r for r in snapshot['new_rows']}
    if len(packet['rows'])!=10 or len(originals)!=10:
        raise ValueError('frozen_scope')
    results=[]
    for row in packet['rows']:
        actual=row['actual'];candidate=actual['candidate']
        if actual!=originals[candidate]:raise ValueError('actual_source_identity')
        archive=row['original_input_archive'];flow=replay_work_archive(archive)
        with gzip.GzipFile(fileobj=io.BytesIO(base64.b64decode(archive['gzip_base64'],validate=True))) as stream:
            raw=stream.read(262145)
        if len(raw)!=archive['raw_bytes'] or hashlib.sha256(raw).hexdigest()!=archive['raw_sha256']:
            raise ValueError('input_archive_identity')
        body=json.loads(raw);work=body['work'];prices={p['close_time']:p for p in work['source']['bars']}
        if flow['bars'][-3:]!=actual['flow_bars']:raise ValueError('flow_replay')
        response=[measure(prices[b['close_time']],prices[b['close_time']-300000]['close'],b,actual['side'])
                  for b in flow['bars'][-3:]]
        if response!=row['price_response']:raise ValueError('price_response_replay')
        native=row['original_native_result'];owner=snapshot['new_owners'][candidate]
        plan=owner['intent']['successor_signal_plan'];record=cash[candidate]
        opened=int(datetime.fromisoformat(record['opened_at']).timestamp()*1000)
        if not work['source']['as_of_ms']<=body['as_of_ms']<=actual['recorded_at']<=opened:
            raise ValueError('causal_clocks')
        if native['source_evidence_id']!=plan['source_evidence_id'] or archive['price_evidence_id']!=plan['source_evidence_id']:
            raise ValueError('price_evidence_identity')
        if native['signal_close_time']!=plan['close_time'] or actual['original_source_close']!=plan['close_time']:
            raise ValueError('source_close_identity')
        if any(D(str(native[k]))!=D(plan[k]) for k in ('stop_price','target_price')):
            raise ValueError('original_geometry_changed')
        order=owner['entry_order'];qty=D(order['executedQty'])
        if qty<=0:raise ValueError('positive_fill_required')
        fill=D(order['cumQuote'])/qty
        # Canonical cash keeps rounded exchange summary; do not silently replace
        # it, or require exact identity with the unrounded cumulative VWAP.
        if D(record['entry_price'])!=D(order['avgPrice']):raise ValueError('cash_fill_summary_identity')
        protections=owner['verified_protection']
        targets=[p for p in protections if p['orderType']=='TAKE_PROFIT_MARKET']
        if len(targets)!=1:raise ValueError('one_recorded_target_required')
        target=D(targets[0]['triggerPrice']);original_stop=D(owner['original_stop_price'])
        reference=D(str(native['signal_reference']));public=D(plan['entry_reference'])
        sign=D(1 if actual['side']=='long' else -1)
        if sign*(fill-original_stop)<=0:raise ValueError('positive_original_risk')
        results.append(dict(candidate=candidate,symbol=actual['symbol'],side=actual['side'],outcome=actual['outcome'],
            net=actual['net'],source_reference=str(reference),public_plan_vwap=str(public),actual_fill_vwap=str(fill),
            source_to_public_plan_adverse_bps=str(sign*(public/reference-1)*10000),
            public_plan_to_demo_fill_adverse_bps=str(sign*(fill/public-1)*10000),
            original_unquantized_stop=str(original_stop),recorded_target_trigger=str(target),
            gross_target_r_at_fill_vs_original_stop=str(sign*(target-fill)/(sign*(fill-original_stop))),
            public_net_target_r_if_target_hits=plan['estimated_public_net_target_r'],
            regime_context=native['regime_context'],price_response=response))
    if len({r['candidate'] for r in results})!=10:raise ValueError('duplicate_candidate')
    return dict(rows=results,all30_price_response_replayed_exact=True,all10_cash_source_clock_geometry_verified=True,
        entry_price_decomposition_not_pure_slippage=True,target_payoff_not_expectancy=True,
        historical_protection_receipts_not_current_exchange_audit=True,request_count=0,financial_writes=0,
        economic_validation=False)


def main():
    parser=argparse.ArgumentParser()
    for name in ('packet','source','snapshot','output'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();raw={k:getattr(args,k).read_bytes() for k in ('packet','source','snapshot')}
    expected={'source':'f8b916dffd2a5780b072404072c2be4aba076d39a7bb1e4bbc3d43fdbe8c6c71',
              'snapshot':'f0a25bef03d23eb53511b33fcd6153469cf6ff7b3e5325dbcada00e4e5f2324d'}
    hashes={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()}
    if any(hashes[k]!=v for k,v in expected.items()):raise ValueError('frozen_input_pin')
    packet,source,snapshot=(json.loads(raw[k]) for k in ('packet','source','snapshot'))
    if packet['source_sha256']!=hashes['source']:raise ValueError('packet_source_pin')
    result=verify(packet,source,snapshot);result['input_hashes']=hashes
    with args.output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'}))


if __name__=='__main__':main()
