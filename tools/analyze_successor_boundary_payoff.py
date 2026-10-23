"""Stored-owner risk-normalized fixed-cohort payoff, read-only ledger.

Not exchange-fill reauthentication, a fitted rule, or a counterfactual strategy.
"""
import argparse
from collections import Counter
from contextlib import closing
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
import sqlite3
from statistics import median


def join(features,inventory,ledger):
    originals={row['successor_candidate_id']:row for row in inventory['rows']}
    rows=[];unknown=[]
    with closing(sqlite3.connect(ledger.as_uri()+'?mode=ro',uri=True)) as db:
        for feature in features['rows']:
            identity=feature['candidate'];row=originals.get(identity)
            saved=db.execute('SELECT state,payload FROM reservations WHERE candidate=?',(identity,)).fetchone()
            if not row or not saved:
                unknown.append(dict(candidate=identity,reason='source_or_owner_missing'));continue
            owner=json.loads(saved[1]);plan=owner.get('intent',{}).get('source_plan') or {}
            if (saved[0]!='CLOSED' or plan.get('plan_hash')!=row['plan_hash']
                or plan.get('symbol')!=row['symbol'] or plan.get('side')!=row['side']
                or row['symbol']!=feature['symbol'] or row['side']!=feature['side']
                or row['outcome']!=feature['outcome'] or D(row['net_pnl_usdt'])!=D(feature['net'])):
                unknown.append(dict(candidate=identity,reason='immutable_owner_join_mismatch'));continue
            entry=owner.get('entry_order') or {}
            sign=D(1 if row['side']=='long' else -1)
            risk=sign*(D(str(entry['avgPrice']))-D(str(owner['original_stop_price'])))*D(str(entry['executedQty']))
            if risk<=0:raise ValueError('initial_fill_risk_invalid')
            rows.append(dict(feature,initial_fill_risk_usdt=str(risk),net_r=str(D(feature['net'])/risk)))
    groups=[]
    for confirmed in (False,True):
        for route in ('all','CLOSED_5M_BREAKOUT','CLOSED_5M_RETEST_RECLAIM'):
            group=[row for row in rows if row['chosen_boundary_confirmed']==confirmed
                and (route=='all' or row['route']==route)]
            if not group:continue
            outcomes={}
            for outcome in ('stop','profit_lock','tp1'):
                subset=[row for row in group if row['outcome']==outcome]
                if subset:outcomes[outcome]=dict(count=len(subset),
                    net_usdt=str(sum((D(row['net']) for row in subset),D(0))),
                    mean_net_r=str(sum((D(row['net_r']) for row in subset),D(0))/len(subset)),
                    median_risk_usdt=str(median(D(row['initial_fill_risk_usdt']) for row in subset)))
            total=sum((D(row['net_r']) for row in group),D(0))
            groups.append(dict(route=route,chosen_boundary_confirmed=confirmed,count=len(group),
                outcomes=outcomes,net_usdt=str(sum((D(row['net']) for row in group),D(0))),
                sum_net_r=str(total),mean_net_r=str(total/len(group))))
    return dict(rows=rows,unavailable=unknown,groups=groups,
        evidence_scope='EXACT_STORED_CLOSED_OWNER_NOT_EXCHANGE_REAUTHENTICATION',
        initial_risk_basis='FILLED_AVERAGE_PRICE_AND_ORIGINAL_STOP_AND_FILLED_QUANTITY',
        financial_writes=0,exchange_requests=0,threshold_search=False,economic_validation=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('features','inventory','ledger','output'):parser.add_argument(name,type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('new_output_required')
    raw=args.features.read_bytes();inventory=args.inventory.read_bytes()
    if len(raw)>32*1024**2 or len(inventory)>32*1024**2:raise ValueError('cold_bound')
    result=join(json.loads(raw),json.loads(inventory),args.ledger.resolve())
    result.update(features_sha256=hashlib.sha256(raw).hexdigest(),inventory_sha256=hashlib.sha256(inventory).hexdigest())
    args.output.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({key:value for key,value in result.items() if key!='rows'}))


if __name__=='__main__':main()
