"""Saved7point causal OI replay plus inert native consumption audit."""
from copy import deepcopy
from decimal import Decimal as D
import argparse
import hashlib
import json
from pathlib import Path
from tools.audit_successor_entry_information_use import decision,measure as native_measure
from tools.audit_successor_positioning_availability import measure


def verify(source,oi,policy):
    by={r['candidate']:r for r in oi['rows']}
    if len(by)!=6 or set(by)!={r['candidate'] for r in source['rows']}:raise ValueError('six_membership')
    rows=[]
    for r in source['rows']:
        evidence=by[r['candidate']]
        if evidence['state']!='MEASURED':raise ValueError('all_measured')
        rebuilt=measure(r,evidence['selected_receipts'])
        if rebuilt!=evidence:raise ValueError('full_saved_oi_measurement')
        ctx=dict(candidate=r['candidate'],symbol=r['symbol'],side=r['side'],context_present=True,
            conflicting_context=r['conflicting_context'],context=r['context'])
        baseline=native_measure(r,ctx,policy)['baseline'];p=r['pattern'];at=p['as_of_ms']
        bars=[b for b in r['causal_pre_bars'] if p['decision_time']-11*300000<=b['close_time']<=p['signal_close_time']]
        structure=deepcopy(r['context']['structures'][r['side']]);structure['positioning_context']=evidence
        alternate=decision(structure,bars,[p['barrier_evidence']] if p['barrier_evidence'] else [],policy,at)
        rows.append(dict(candidate=r['candidate'],symbol=r['symbol'],state='VERIFIED',
            source_receipt_clock_verified=True,native_decision_unchanged_with_positioning=alternate==baseline,
            baseline=baseline,quantity_delta=evidence['oi_quantity_change_30m'],
            value_delta=evidence['oi_value_change_30m'],new_field_is_not_live_ingestion_contract=True))
    return dict(rows=rows,all_saved_oi_fields_reproduced=True,native_unchanged=sum(r['native_decision_unchanged_with_positioning'] for r in rows),
        role='COLD_FEATURE_AVAILABILITY_AND_CONSUMPTION_NOT_DIRECTIONAL_EDGE_OR_FULL_PIPELINE_ACCEPTANCE',
        raw_oi_journal_independent_replay=False,economic_validation=False,runtime_authority='NONE',exchange_requests=0,financial_writes=0)


def main():
    p=argparse.ArgumentParser()
    for k in ('source','oi','policy','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();raw={k:getattr(a,k).read_bytes() for k in ('source','oi','policy')}
    result=verify(*(json.loads(raw[k]) for k in ('source','oi','policy')))
    result['input_sha256']={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()}
    result['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with a.output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps(dict(cases=len(result['rows']),native_unchanged=result['native_unchanged'],all_fields_reproduced=True)))


if __name__=='__main__':main()
