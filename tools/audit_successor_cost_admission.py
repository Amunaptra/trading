"""Replay existing admission algebra; never change risk or financial policy."""
import argparse,hashlib,json
from collections import Counter,defaultdict
from decimal import Decimal as D
from pathlib import Path
from statistics import mean

def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True).encode()).hexdigest()
def positive(x):
    if isinstance(x,bool):raise ValueError('boolean_cost')
    value=D(str(x))
    if not value.is_finite() or value<=0:raise ValueError('nonpositive_cost')
    return value
def near(a,b):
    if abs(a-b)>max(D('1e-10'),abs(b)*D('1e-9')):raise ValueError('frozen_arithmetic_disagreement')

def bounds(cost,risk,reward,max_cost,min_net):
    cost,risk,reward,max_cost,min_net=map(positive,(cost,risk,reward,max_cost,min_net))
    lower=cost/max_cost;upper=(reward-cost)/min_net
    return dict(lower=str(lower),upper=str(upper),cost_pass=risk>=lower,net_pass=risk<=upper,
                cost_r=str(cost/risk),net_target_r=str((reward-cost)/risk))

def audit(inventory,policy):
    policy_hash=digest(policy)
    if policy_hash!='291652e97cfc4901fa0605cfa61184879d776016d97f618f6c30295b889ff65f':raise ValueError('original_semantic_policy_required')
    rows=[];unknown=[]
    for control in inventory['patterns']:
        if control['result']['status']!='ENTRY_WINDOW_OBSERVED':continue
        if control['versions']['entry_policy_sha256']!=policy_hash:raise ValueError('different_policy_version')
        matches=[r for r in control['market_results'] if r.get('join') is not None]
        if len(matches)>1:raise ValueError('ambiguous_market_evidence')
        if not matches or matches[0]['join']['status']=='UNAVAILABLE':
            unknown.append(dict(candidate_id=control['candidate_id'],market_results=control['market_results']));continue
        join=matches[0]['join'];cost=join['cost'];geometry=join['current_geometry'];side=control['side']
        C=positive(cost['estimated_total_cost_usdt']);S=positive(cost['stop_risk_usdt'])
        entry=positive(geometry['entry_vwap']);risk=positive(geometry['risk_distance']);notional=positive(cost['entry_notional_usdt'])
        qty=notional/entry;sign=D(1 if side=='long' else -1)
        reward_distance=sign*(positive(geometry['target_price'])-entry)
        stop_distance=sign*(entry-positive(geometry['stop_price']))
        W=positive(qty*reward_distance)
        near(stop_distance,risk);near(qty*risk,S)
        near(C,positive(cost['roundtrip_fee_usdt'])+D(str(cost['roundtrip_book_cost_usdt'])))
        near(positive(cost['gross_target_r']),W/S)
        near(positive(cost['estimated_cost_r']),C/S)
        near(D(str(cost['cost_adjusted_target_r'])),(W-C)/S)
        predicted=[]
        if D(str(geometry['entry_extension_r']))>D(str(policy['max_entry_extension_r'])):predicted.append('current_entry_extension_above_ceiling')
        room=geometry['remaining_target_space_r']
        if room is None or D(str(room))<D(str(policy['min_remaining_target_space_r'])):predicted.append('current_remaining_target_space_insufficient')
        if D(str(cost['estimated_cost_r']))>D(str(policy['max_cost_r'])):predicted.append('current_cost_r_above_ceiling')
        if D(str(cost['cost_adjusted_target_r']))<D(str(policy['min_net_target_r'])):predicted.append('current_net_target_r_below_floor')
        expected=sorted(predicted) or ['closed_5m_and_current_market_joined']
        if expected!=join['reason_codes']:raise ValueError('native_reason_disagreement')
        if join['status']!=('WAIT_MARKET_GEOMETRY' if predicted else 'ENTRY_MARKET_WINDOW_OBSERVED'):raise ValueError('native_status_disagreement')
        b=bounds(C,S,W,policy['max_cost_r'],policy['min_net_target_r'])
        if b['cost_pass']!=(D(str(cost['estimated_cost_r']))<=D(str(policy['max_cost_r']))) or b['net_pass']!=(D(str(cost['cost_adjusted_target_r']))>=D(str(policy['min_net_target_r']))):raise ValueError('bound_predicate_disagreement')
        rows.append(dict(candidate_id=control['candidate_id'],symbol=control['symbol'],side=side,close_time=control['close_time'],
                         versions=control['versions'],status=join['status'],reason_codes=expected,notional=str(notional),
                         cash_cost=str(C),cash_stop_risk=str(S),gross_cash_reward=str(W),bounds=b))
    if len(rows)!=353 or len(unknown)!=41:raise ValueError('original_394_job_denominator')
    cells=defaultdict(lambda:defaultdict(list))
    for row in rows:cells[(row['close_time'],row['side'],json.dumps(row['versions'],sort_keys=True))][row['status']].append(row)
    matched=[];unmatched=0
    for key,groups in sorted(cells.items()):
        a=groups.get('ENTRY_MARKET_WINDOW_OBSERVED');b=groups.get('WAIT_MARKET_GEOMETRY')
        if not a or not b:unmatched+=1;continue
        def logs(group):return {k:mean(positive(r[k]).ln() for r in group) for k in ('cash_cost','cash_stop_risk')}
        x,y=logs(a),logs(b);C=x['cash_cost']-y['cash_cost'];S=x['cash_stop_risk']-y['cash_stop_risk']
        matched.append(dict(close_time=key[0],side=key[1],versions=json.loads(key[2]),selected_ids=[r['candidate_id'] for r in a],
            waiting_ids=[r['candidate_id'] for r in b],log_cash_cost_ratio=str(C),log_cash_risk_ratio=str(S),log_cost_r_ratio=str(C-S)))
    groups=[]
    for side in ('all','long','short'):
        sub=[c for c in matched if side=='all' or c['side']==side]
        values={k:mean(D(c[k]) for c in sub) if sub else None for k in ('log_cash_cost_ratio','log_cash_risk_ratio','log_cost_r_ratio')}
        groups.append(dict(side=side,cells=len(sub),mean_logs={k:str(v) if v is not None else None for k,v in values.items()},
                           geometric_ratios={k:str(v.exp()) if v is not None else None for k,v in values.items()}))
    return dict(rows=rows,unknown_jobs=unknown,reason_counts=dict(Counter(reason for r in rows for reason in r['reason_codes'])),
                matched_cells=matched,unmatched_cells=unmatched,decomposition=groups)

def main():
    p=argparse.ArgumentParser()
    for key in ('inventory','policy','contract','output'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():raise ValueError('immutable_output_exists')
    raw=a.inventory.read_bytes();h=hashlib.sha256(raw).hexdigest()
    if h!='de2fa0984869c7dbdcf1b13c24e400248100af6f5cf62c7363bf81cb239c406c':raise ValueError('pinned_inventory')
    inv=json.loads(raw);del raw;policy=json.loads(a.policy.read_bytes())
    result=dict(schema='SuccessorCostAdmissionAlgebraV1',runtime_authority='NONE',economic_cure='OPEN',
                inventory_sha256=h,policy_semantic_sha256=digest(policy),contract_sha256=hashlib.sha256(a.contract.read_bytes()).hexdigest(),**audit(inv,policy))
    with a.output.open('x',encoding='utf-8',newline='\n') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps(dict(rows=len(result['rows']),unknown_jobs=len(result['unknown_jobs']),reason_counts=result['reason_counts'],decomposition=result['decomposition'])))

if __name__=='__main__':main()
