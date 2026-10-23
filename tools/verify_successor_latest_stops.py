"""No-network replay of frozen current delta and exact exchange evidence."""
import argparse
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from tools.audit_successor_latest_stops import reconcile
from tools.analyze_successor_current_loss_delta import analyze


def main():
    p=argparse.ArgumentParser()
    for name in ('snapshot','baseline','previous','exchange','output'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();loaded={};pins={}
    for k in ('snapshot','baseline','previous','exchange'):
        raw=getattr(a,k).read_bytes();pins[k]=hashlib.sha256(raw).hexdigest();loaded[k]=json.loads(raw)
    if pins['snapshot']!='1404945707f8806c277edaec3b5746d9505750deab0d067d7443cf03b395988c':raise ValueError('snapshot_pin')
    if pins['exchange']!='fa4804c0475026d885a36c6a4da2c3e0dc023445d73cd3c50a59d0d7e1e623ce':raise ValueError('exchange_pin')
    if pins['baseline']!='c7eabd5b50ffce495e73a909827ca35e4d47ad87bd7983e0e242843c9db78654':raise ValueError('baseline_pin')
    if pins['previous']!='99f4203902d2d96dca9b4a7e2cc6650c8dfbce7646f0cf2d458ae0e4e5531d9f':raise ValueError('previous_pin')
    derived=analyze(loaded['snapshot'],loaded['baseline'])
    previous={r['successor_candidate_id']:r for r in loaded['previous']['new_rows']}
    current={r['successor_candidate_id']:r for r in loaded['snapshot']['new_rows']}
    if not set(previous)<=set(current):raise ValueError('previous_membership')
    for cid,old in previous.items():
        for k in ('plan_hash','symbol','side','opened_at','closed_at','realized_pnl_usdt','commission_usdt','net_pnl_usdt'):
            if old[k]!=current[cid][k]:raise ValueError('prior_changed:'+k)
    additional=[r for cid,r in current.items() if cid not in previous]
    rows=[]
    for r in loaded['exchange']['rows']:
        cid=r['candidate'];ev=r['read_evidence'];owner=loaded['snapshot']['new_owners'][cid]
        actual=reconcile(current[cid],owner,ev['orders'],ev['fills'],ev['algo'],ev['ledger_state'])
        if actual!={k:v for k,v in r.items() if k!='read_evidence'}:raise ValueError('exchange_replay')
        if actual['passed'] is not True:raise ValueError('failed_case')
        rows.append(actual)
    stops={cid for cid,r in current.items() if r['outcome']=='stop'}
    if {r['candidate'] for r in rows}!=stops or len(rows)!=2:raise ValueError('stop_membership')
    result=dict(snapshot_captured_at=loaded['snapshot']['captured_at'],canonical_updated_at=loaded['snapshot']['canonical_updated_at'],
        input_pins=pins,all_eligible_count=derived['total_count'],all_eligible_net=derived['total_net'],
        additional_since_previous_count=len(additional),
        additional_since_previous_net=str(sum((D(r['net_pnl_usdt']) for r in additional),D(0))),
        all_new_versus204=derived['new_rows'],exact_stop_replay=rows,
        exchange_v2_signed_gets=loaded['exchange']['signed_demo_gets'],whole_turn_signed_gets=20,
        independent_local_replay=True,current_exchange_inventory_verified=False,
        funding_settlement_verified=False,economic_cure='OPEN',runtime_authority='NONE')
    with a.output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k not in ('all_new_versus204','exact_stop_replay')}))


if __name__=='__main__':main()
