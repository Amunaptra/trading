"""Exact latest-six native replay and descriptive context, never admission."""
import argparse
import hashlib
import json
from pathlib import Path
from tools.audit_successor_entry_information_use import analyze as replay
from tools.audit_successor_remaining_signal_origin import semantic_row
from tools.analyze_successor_impulse_origin import measure as origin
from tools.analyze_successor_native_source_shape import measure as shape


def analyze(source,risk,policy):
    contexts=dict(rows=[dict(candidate=r['candidate'],symbol=r['symbol'],side=r['side'],context_present=r['context'] is not None,
        conflicting_context=r['conflicting_context'],context=r['context']) for r in source['rows']])
    native=replay(source,contexts,policy)
    owners={r['candidate']:dict(r,cohort='NEW_SIX_AFTER206') for r in risk['all_new_versus204']}
    rows=[];unknown=[]
    for r in source['rows']:
        try:
            semantics=semantic_row(r,owners[r['candidate']])
            impulse=origin(r)
            candle=shape(r,policy['base_bars'])
            p=r['pattern']
            rows.append(dict(candidate=r['candidate'],symbol=r['symbol'],side=r['side'],outcome=r['outcome'],net=r['net'],
                signal_close=p['signal_close_time'],first_closed_cross=p['first_breakout_close_time'],
                current_is_first_closed_cross=p['signal_close_time']==p['first_breakout_close_time'],
                semantics=semantics,origin=impulse['origin'],shape=candle,
                original_source_evidence_id=p['source_evidence_id']))
        except (ValueError,KeyError,TypeError) as exc:unknown.append(dict(candidate=r['candidate'],reason=str(exc)))
    return dict(rows=rows,unknown=unknown,native_replay=native,denominator=len(source['rows']),
        runtime_authority='NONE',exchange_requests=0,financial_writes=0,threshold_search=False,
        economic_validation=False,causal_loss_explanation_verified=False)


def main():
    p=argparse.ArgumentParser()
    for k in ('source','risk','policy','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();loaded={};pins={}
    for k in ('source','risk','policy'):
        raw=getattr(a,k).read_bytes()
        if len(raw)>32*1024**2:raise ValueError('input_bound')
        pins[k]=hashlib.sha256(raw).hexdigest();loaded[k]=json.loads(raw)
    if len(loaded['source']['rows'])!=6 or loaded['source']['unknown']:raise ValueError('full_six')
    policy_sha=hashlib.sha256(json.dumps(loaded['policy'],sort_keys=True).encode()).hexdigest()
    if any(r['context']['entry_policy_sha256']!=policy_sha for r in loaded['source']['rows']):raise ValueError('policy_identity')
    result=analyze(loaded['source'],loaded['risk'],loaded['policy'])
    result.update(input_pins=pins,implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with a.output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps(dict(denominator=result['denominator'],unknown=result['unknown'],
        native={k:v for k,v in result['native_replay'].items() if k!='rows'},
        cases=[dict(symbol=r['symbol'],side=r['side'],outcome=r['outcome'],first_cross=r['current_is_first_closed_cross'],
            archetype=r['semantics']['context_archetype'],hourly_age=r['semantics']['hourly_impulse_age'],
            origin_status=r['origin']['status'],origin_cross_age=r['origin'].get('bars_since_first_cross')) for r in result['rows']])) )


if __name__=='__main__':main()
