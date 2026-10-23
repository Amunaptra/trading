"""Exact observed-risk weighting identity; not a counterfactual sizing backtest."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib,json
from pathlib import Path
from statistics import median


def measure(row,stop,*,source):
    entry=D(str(row['entry_price']));stop=D(str(stop));qty=D(str(row['qty']))
    if row['side'] not in ('long','short') or qty<=0 or (entry-stop)*(1 if row['side']=='long' else -1)<=0:
        raise ValueError('initial_risk_geometry_invalid')
    risk=abs(entry-stop)*qty;net=D(row['net_pnl_usdt'])
    return dict(candidate=row['successor_candidate_id'],symbol=row['symbol'],side=row['side'],outcome=row['outcome'],
        cohort=row['cohort'],net=str(net),initial_stop=str(stop),initial_risk=str(risk),net_r=str(net/risk),
        actual_entry_notional=str(entry*qty),risk_basis=source)


def decompose(rows):
    if not rows:return dict(n=0)
    risks=[D(r['initial_risk']) for r in rows];returns=[D(r['net_r']) for r in rows]
    mean=sum(risks,D(0))/len(rows);sum_r=sum(returns,D(0));net=sum((D(r['net']) for r in rows),D(0))
    direction_term=mean*sum_r;weight_term=sum(((risk-mean)*ret for risk,ret in zip(risks,returns)),D(0))
    residual=net-direction_term-weight_term
    if abs(residual)>D('1e-20'):raise ValueError('risk_decomposition_residual')
    return dict(n=len(rows),outcomes=dict(Counter(r['outcome'] for r in rows)),actual_net=str(net),
        sum_observed_net_r=str(sum_r),mean_actual_initial_risk=str(mean),median_actual_initial_risk=str(median(risks)),
        equal_weight_algebra_term=str(direction_term),risk_return_covariance_term=str(weight_term),residual=str(residual),
        risk_by_outcome={out:dict(n=len(chosen),median=str(median(chosen))) for out in ('stop','profit_lock','tp1')
            if (chosen:=[D(r['initial_risk']) for r in rows if r['outcome']==out])},
        worst=[{k:r[k] for k in ('candidate','symbol','net','initial_risk','net_r','actual_entry_notional')} for r in sorted(rows,key=lambda r:D(r['net']))[:3]])


def main():
    parser=argparse.ArgumentParser()
    for name in ('original','fills','remaining','output'):parser.add_argument(name,type=Path)
    a=parser.parse_args();raw={k:getattr(a,k).read_bytes() for k in ('original','fills','remaining')}
    x={k:json.loads(v) for k,v in raw.items()};fills={r['candidate']:r for r in x['fills']['rows']}
    if not x['fills']['passed'] or len(x['original']['rows'])!=100:raise ValueError('verified_original_required')
    rows=[];unknown=[]
    for row in x['original']['rows']:
        cid=row['successor_candidate_id'];f=fills[cid]
        if not f['passed'] or D(f['actual_net_excluding_funding'])!=D(row['net_pnl_usdt']):raise ValueError('original_fill_net_mismatch')
        stop=f.get('original_stop',row['plan_geometry']['stop'])
        rows.append(measure(dict(row,cohort='original100'),stop,source='FILL_AUDIT_INITIAL_STOP' if 'original_stop' in f else 'FROZEN_OWNER_INITIAL_GEOMETRY'))
    for row in x['remaining']['rows']:
        cid=row['successor_candidate_id'];owner=x['remaining']['owners'].get(cid)
        if owner is None:unknown.append(dict(candidate=cid,reason='immutable_owner_unavailable'));continue
        plan=owner['intent']['source_plan'];entry=owner['entry_order']
        if (plan['candidate_id']!=cid or plan['plan_hash']!=row['plan_hash'] or plan['symbol']!=row['symbol'] or
            D(entry['executedQty'])!=D(row['qty']) or D(entry['avgPrice'])!=D(row['entry_price'])):
            raise ValueError('canonical_initial_owner_mismatch')
        rows.append(measure(row,plan['initial_stop'],source='FROZEN_IMMUTABLE_OWNER_INITIAL_STOP_CANONICAL_FILLS_NOT_REQUERIED'))
    groups=[]
    for cohort in ('original100','remaining43','AFTER_CUTOFF_OPEN_AND_CLOSE','PREEXISTING_OR_DELAYED_CLOSURE'):
        for side in ('all','long','short'):
            selected=[r for r in rows if (r['cohort']!='original100' if cohort=='remaining43' else r['cohort']==cohort) and (side=='all' or r['side']==side)]
            groups.append(dict(cohort=cohort,side=side,**decompose(selected)))
    result=dict(rows=rows,groups=groups,unknown=unknown,source_hashes={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()},
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        financial_writes=0,exchange_requests=0,economic_validation=False,
        scope='OBSERVED_NET_R_AND_RISK_COVARIANCE_IDENTITY_NOT_EQUAL_RISK_COUNTERFACTUAL_OR_PROFIT_PROOF')
    with a.output.open('x',encoding='utf-8') as out:json.dump(result,out,indent=2)
    print(json.dumps({'groups':[{k:g[k] for k in ('cohort','side','n','actual_net','sum_observed_net_r','risk_return_covariance_term') if k in g} for g in groups],'unknown':unknown}))


if __name__=='__main__':main()
