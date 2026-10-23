"""Frozen closure ownership and timeframe semantics; never an admission rule."""
import argparse
import hashlib
import json
import math
from decimal import Decimal as D
from pathlib import Path

from tools.audit_successor_context_archetypes import classify
from tools.audit_successor_entry_information_use import analyze as replay
from tools.attribute_successor_risk_weights import decompose


def semantic_row(row, risk):
    p = row['pattern']; context = row['context']
    if row['conflicting_context'] or not context:
        raise ValueError('causal_context_unavailable')
    s = context['structures'][row['side']]
    if not (s['decision_time'] == p['decision_time'] == s['source_1h_close']
            < p['signal_close_time'] <= p['as_of_ms']):
        raise ValueError('native_source_clock_mismatch')
    if context['receipt_cutoff_ms'] > p['as_of_ms']:
        raise ValueError('late_context')
    if (risk['candidate'] != row['candidate'] or risk['symbol'] != row['symbol']
            or risk['side'] != row['side'] or risk['outcome'] != row['outcome']
            or risk['cohort'] != row['cohort'] or D(risk['net']) != D(row['net'])):
        raise ValueError('risk_owner_mismatch')
    hourly = float(s['movement']['risk_distance'])
    native = abs(float(p['signal_reference']) - float(p['stop_price']))
    if not all(math.isfinite(v) and v > 0 for v in (hourly, native)):
        raise ValueError('risk_clock_invalid')
    return dict(candidate=row['candidate'], symbol=row['symbol'], side=row['side'],
                cohort=row['cohort'], outcome=row['outcome'], net=row['net'],
                net_r=risk['net_r'], initial_risk=risk['initial_risk'],
                context_archetype=classify(row['side'], p['regime_context']),
                route=p['route'], hourly_reference=s['signal_reference'],
                native_reference=p['signal_reference'], hourly_risk_distance=hourly,
                native_risk_distance=native, hourly_to_native_risk_ratio=hourly/native,
                hourly_impulse_age=s['movement']['impulse_age_bars'],
                hourly_extension_r=s['movement']['pre_entry_extension_r'],
                native_extension_r=p['entry_extension_r'],
                hourly_remaining_room_r=s['movement']['remaining_target_space_r'],
                native_remaining_room_r=p['remaining_target_space_r'],
                semantics='HOURLY_EMA_AGE_AND_ATR_R_NOT_5M_IMPULSE_AGE_OR_NATIVE_STOP_R')


def analyze(source, risk_report, policy):
    ids=[r['candidate'] for r in source['rows']]
    if len(ids)!=len(set(ids)):raise ValueError('duplicate_source_owner')
    risk={r['candidate']:r for r in risk_report['rows']}
    if len(risk)!=len(risk_report['rows']):raise ValueError('duplicate_risk_owner')
    if set(ids)-risk.keys():raise ValueError('missing_risk_owner')
    contexts=dict(rows=[dict(candidate=r['candidate'],symbol=r['symbol'],side=r['side'],
        context_present=bool(r['context']),conflicting_context=r['conflicting_context'],
        context=r['context']) for r in source['rows']])
    native_replay=replay(source,contexts,policy)
    rows=[];unknown=[]
    for row in source['rows']:
        try:rows.append(semantic_row(row,risk[row['candidate']]))
        except (ValueError,KeyError,TypeError) as exc:
            unknown.append(dict(candidate=row['candidate'],reason=str(exc)))
    groups=[]
    for key in sorted({(r['cohort'],r['side'],r['context_archetype']) for r in rows}):
        chosen=[risk[r['candidate']] for r in rows
                if (r['cohort'],r['side'],r['context_archetype'])==key]
        groups.append(dict(cohort=key[0],side=key[1],context_archetype=key[2],**decompose(chosen)))
    return dict(rows=rows,semantic_unknown=unknown,native_replay=native_replay,groups=groups,
                source_denominator=len(ids),exchange_requests=0,financial_writes=0,
                runtime_authority='NONE',execution_authority='NONE',economic_validation=False,
                threshold_search=False,regime_gate_promoted=False,
                interpretation='DESCRIPTIVE_CLOCK_OWNERSHIP_NOT_LOSS_CAUSALITY_OR_PROFIT_PROOF')


def main():
    parser=argparse.ArgumentParser()
    for key in ('source','risk','policy','output'):parser.add_argument(key,type=Path)
    args=parser.parse_args();raw={}
    for key in ('source','risk','policy'):
        path=getattr(args,key)
        if path.stat().st_size>32*1024**2:raise ValueError('cold_bound')
        raw[key]=path.read_bytes()
    source=json.loads(raw['source'])
    # Runtime policy identity is sorted JSON with default separators, not file bytes.
    policy_sha=hashlib.sha256(json.dumps(json.loads(raw['policy']),sort_keys=True).encode()).hexdigest()
    if any(r['context']['entry_policy_sha256']!=policy_sha for r in source['rows']):
        raise ValueError('frozen_policy_sha_mismatch')
    result=analyze(source,json.loads(raw['risk']),json.loads(raw['policy']))
    result['source_sha256']={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()}
    result['frozen_entry_policy_semantic_sha256']=policy_sha
    result['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    import research_lab.cpc_successor_v1.entry_window_v2 as native
    result['native_sha256']=hashlib.sha256(Path(native.__file__).read_bytes()).hexdigest()
    with args.output.open('x',encoding='utf-8') as stream:json.dump(result,stream,indent=2)
    print(json.dumps(dict(denominator=result['source_denominator'],unknown=result['semantic_unknown'],
        native={k:v for k,v in result['native_replay'].items() if k!='rows'},
        groups=[{k:g[k] for k in ('cohort','side','context_archetype','n','actual_net','sum_observed_net_r')}
                for g in result['groups']])))


if __name__=='__main__':main()
