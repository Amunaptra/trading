"""Saved geometry fee arithmetic and actual-entry flow evidence, no IO to venue."""
import argparse
from collections import Counter
from datetime import datetime
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path

from research_lab.cpc_successor_v1.aggressor_flow_v1 import normalize_flow


def main():
    p=argparse.ArgumentParser()
    for name in ('local','nas','fresh','snapshot','output'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();raw={name:getattr(a,name).read_bytes() for name in ('local','nas','fresh','snapshot')}
    data={name:json.loads(value) for name,value in raw.items()}
    if data['local']!=data['nas']:raise ValueError('full_geometry_platform_parity')
    known=0
    for row in data['nas']['rows']:
        value=row['payoff'];g=row['original_geometry']
        if not value['known']:
            if row['path_state'] in ('TARGET_FIRST','STOP_FIRST'):raise ValueError('resolved_omitted')
            continue
        side=D(1 if row['side']=='long' else -1);entry=D(str(g['signal_reference']));risk=D(str(g['risk_distance']))
        exit_price=D(value['exit']);fee=D('0.0005')
        if row['path_state']=='STOP_FIRST' and exit_price!=D(str(g['stop_price'])):raise ValueError('stop_changed')
        if row['path_state']=='TARGET_FIRST' and exit_price!=D(str(g['target_price'])):raise ValueError('target_changed')
        gross=side*(exit_price/entry-1);cost=fee*(1+exit_price/entry)
        gross_r=side*(exit_price-entry)/risk;cost_r=fee*(entry+exit_price)/risk
        expected=dict(gross_fraction=gross,fee_fraction=cost,net_fraction=gross-cost,
                      gross_r=gross_r,fee_r=cost_r,net_r=gross_r-cost_r)
        if any(D(value[key])!=measured for key,measured in expected.items()):raise ValueError('fee_arithmetic')
        known+=1
    fresh=data['fresh'];snapshot=data['snapshot'];cohort={r['successor_candidate_id']:r for r in snapshot['new_rows']}
    if fresh['matched']!=10 or fresh['missing']:raise ValueError('actual_scope')
    checks=[]
    for row in fresh['rows']:
        cash=cohort[row['candidate']];signal=snapshot['new_owners'][row['candidate']]['intent']['successor_signal_plan']
        for field in ('symbol','side','outcome','opened_at','closed_at'):
            if row[field]!=cash[field]:raise ValueError('cash_identity')
        if D(row['net'])!=D(cash['net_pnl_usdt']):raise ValueError('cash_net')
        if row['source_evidence_id']!=signal['source_evidence_id'] or row['original_source_close']!=signal['close_time']:
            raise ValueError('source_identity')
        opened=int(datetime.fromisoformat(cash['opened_at']).timestamp()*1000)
        if not row['source_as_of']<=row['recorded_at']<=opened:raise ValueError('future_knowledge')
        bars=row['flow_bars']
        for bar in bars:
            for observation in bar['observations']:
                measured=normalize_flow(observation['raw_fields'])
                if any(observation[key]!=value for key,value in measured.items()):raise ValueError('flow_raw_measurement')
                if observation['observed_at_ms']>row['source_as_of']:raise ValueError('post_entry_flow')
        direction=1 if row['side']=='long' else -1
        for selected,key in ((bars[-1:],'last5m_pressure'),(bars,'three5m_pressure')):
            total=sum((D(bar['values']['quote_volume']) for bar in selected),D(0))
            delta=sum((D(bar['values']['signed_quote_delta']) for bar in selected),D(0))
            value=delta/total*direction
            if D(row[key]['relative_to_side_fraction'])!=value:raise ValueError('pressure_arithmetic')
        checks.append(dict(candidate=row['candidate'],symbol=row['symbol'],outcome=row['outcome'],last=row['last5m_pressure']['direction']))
    report=dict(input_hashes={name:hashlib.sha256(value).hexdigest() for name,value in raw.items()},
        all2286_geometry_paths_and_payoffs_platform_exact=True,known_proxy_arithmetic_replayed=known,
        actual10_cash_and_flow_clocks_exact=True,actual10=checks,
        last_pressure_directions=dict(Counter(r['last'] for r in checks)),
        fee_assumption_not_account_fee=True,independent_raw_journal_replay=False,
        financial_writes=0,request_count=0,economic_validation=False)
    with a.output.open('x',encoding='utf-8') as out:json.dump(report,out,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in report.items() if k!='actual10'}))


if __name__=='__main__':main()
