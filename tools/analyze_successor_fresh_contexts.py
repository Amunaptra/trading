"""Six-after212 causal source reproduction, without changing entry semantics."""
import argparse
import hashlib
import json
from pathlib import Path
from tools.audit_successor_entry_information_use import analyze as replay
from tools.audit_successor_remaining_signal_origin import semantic_row
from tools.analyze_successor_impulse_origin import measure as origin
from tools.analyze_successor_native_source_shape import measure as shape


def analyze(source,attribution,policy):
    if len(source['rows'])!=6 or source['unknown']:raise ValueError('full_six_required')
    policy_sha=hashlib.sha256(json.dumps(policy,sort_keys=True).encode()).hexdigest()
    if any(r['context'] is None or r['context']['entry_policy_sha256']!=policy_sha for r in source['rows']):
        raise ValueError('policy_or_context_identity')
    facts={r['candidate']:dict(r,cohort='FRESH_SIX_AFTER212',initial_risk=r['initial_stop_risk_usdt']) for r in attribution['rows']}
    if set(facts)!={r['candidate'] for r in source['rows']}:raise ValueError('exact_membership')
    context=dict(rows=[dict(candidate=r['candidate'],symbol=r['symbol'],side=r['side'],
        context_present=r['context'] is not None,conflicting_context=r['conflicting_context'],context=r['context']) for r in source['rows']])
    native=replay(source,context,policy);rows=[];unknown=[]
    for r in source['rows']:
        try:
            if r['cohort']!='FRESH_SIX_AFTER212':raise ValueError('cohort_label')
            p=r['pattern'];s=semantic_row(r,facts[r['candidate']]);o=origin(r);c=shape(r,policy['base_bars'])
            rows.append(dict(candidate=r['candidate'],symbol=r['symbol'],side=r['side'],outcome=r['outcome'],net=r['net'],
                source_evidence_id=p['source_evidence_id'],signal_close=p['signal_close_time'],
                first_closed_cross=p['first_breakout_close_time'],
                current_is_first_closed_cross=p['signal_close_time']==p['first_breakout_close_time'],
                semantics=s,origin=o['origin'],shape=c,bookkeeping=facts[r['candidate']]))
        except (ValueError,KeyError,TypeError) as exc:unknown.append(dict(candidate=r['candidate'],reason=str(exc)))
    return dict(denominator=6,rows=rows,unknown=unknown,native_replay=native,
        cohort='FRESH_SIX_AFTER212',runtime_authority='NONE',economic_validation=False,
        causal_loss_explanation_verified=False,exchange_requests=0,financial_writes=0)


def main():
    p=argparse.ArgumentParser()
    for k in ('source','attribution','policy','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();raw={k:getattr(a,k).read_bytes() for k in ('source','attribution','policy')}
    result=analyze(*(json.loads(raw[k]) for k in ('source','attribution','policy')))
    result['input_sha256']={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()}
    result['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with a.output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps(dict(denominator=6,unknown=result['unknown'],native={k:v for k,v in result['native_replay'].items() if k!='rows'},
        cases=[dict(symbol=r['symbol'],side=r['side'],outcome=r['outcome'],first_cross=r['current_is_first_closed_cross'],
            archetype=r['semantics']['context_archetype'],hourly_age=r['semantics']['hourly_impulse_age'],
            origin_status=r['origin']['status'],origin_age=r['origin'].get('bars_since_first_cross')) for r in result['rows']])))


if __name__=='__main__':main()
