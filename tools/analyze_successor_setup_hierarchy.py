"""Causal natural-trade hierarchy and unselected events; no admission rule."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib,json
from pathlib import Path
from statistics import median
from research_lab.cpc_successor_v1 import setup_hierarchy_v3 as h
from tools.analyze_successor_impulse_origin import measure as validate_prefix
from tools.analyze_successor_impulse_birth_payoff import birth_plan
from tools.analyze_successor_motif_payoff import validate_history,follow


def natural_measure(row):
    baseline=validate_prefix(row);state=h.create(row['symbol'])
    for bar in sorted(row['causal_pre_bars'],key=lambda b:b['close_time']):
        state=h.advance(state,bar,as_of_ms=row['pattern']['as_of_ms'])
    return dict(candidate=row['candidate'],symbol=row['symbol'],side=row['side'],outcome=row['outcome'],
        net=row['net'],cohort=row.get('cohort'),native_route=row['pattern']['route'],
        native_extension_r=row['pattern']['entry_extension_r'],hierarchy=h.evidence(state,row['side']),
        original_root_exactly_preserved=baseline['origin']==h.evidence(state,row['side'])['parent'])


def natural(source):
    rows=[];unknown=[]
    for row in source['rows']:
        try:rows.append(natural_measure(row))
        except (ValueError,KeyError,TypeError) as exc:unknown.append(dict(candidate=row['candidate'],reason=str(exc)))
    groups=[]
    labels={(r.get('cohort') or 'source_cohort',r['side'],r['hierarchy']['child_state'],
             r['hierarchy']['child']['structural_class'] if r['hierarchy']['child'] else 'NO_CHILD') for r in rows}
    for key in sorted(labels):
        chosen=[r for r in rows if (r.get('cohort') or 'source_cohort',r['side'],r['hierarchy']['child_state'],
                r['hierarchy']['child']['structural_class'] if r['hierarchy']['child'] else 'NO_CHILD')==key]
        groups.append(dict(cohort=key[0],side=key[1],child_state=key[2],structural_class=key[3],n=len(chosen),
            outcomes=dict(Counter(r['outcome'] for r in chosen)),actual_net=str(sum((D(r['net']) for r in chosen),D(0))),
            median_child_age=median(r['hierarchy']['child_age_bars'] for r in chosen) if key[3]!='NO_CHILD' else None))
    return dict(denominator=len(source['rows']),rows=rows,unknown=unknown,groups=groups,
                roots_exactly_preserved=sum(r['original_root_exactly_preserved'] for r in rows))


def event_groups(rows):
    result=[]
    for kind in ('PARENT_BIRTH','CHILD_BIRTH'):
        classes=sorted({r['structural_class'] for r in rows if r['event_kind']==kind})
        for label in ['all',*classes]:
            for side in ('all','long','short'):
                chosen=[r for r in rows if r['event_kind']==kind and (label=='all' or r['structural_class']==label)
                        and (side=='all' or r['side']==side)]
                resolved=[r for r in chosen if r['ideal_gross_r'] is not None]
                result.append(dict(kind=kind,structural_class=label,side=side,n=len(chosen),
                    states=dict(Counter(r['state'] for r in chosen)),resolved=len(resolved),
                    ideal_mean_r=str(sum((D(r['ideal_gross_r']) for r in resolved),D(0))/len(resolved)) if resolved else None,
                    stress_10bp_mean_r=str(sum((D(r['stress_10bp_r']) for r in resolved),D(0))/len(resolved)) if resolved else None))
    return result


def unselected(archive):
    rows=[];unknown=[];events=Counter()
    for symbol,history in sorted(archive['histories'].items()):
        try:validate_history(symbol,history,archive['saved_at_ms'])
        except (ValueError,KeyError,TypeError) as exc:unknown.append(dict(symbol=symbol,reason=str(exc)));continue
        state=h.create(symbol)
        for i,bar in enumerate(history):
            state=h.advance(state,bar,as_of_ms=bar['received_at_ms'])
            for event in state.events:
                events[event['kind']]+=1
                if event['kind'] not in ('PARENT_BIRTH','CHILD_BIRTH'):continue
                owner=getattr(state.parent,event['side']) if event['kind']=='PARENT_BIRTH' else getattr(state,event['side']+'_child')
                plan=birth_plan(owner,history,i)
                rows.append(dict(symbol=symbol,event_kind=event['kind'],owner=event['owner'],
                    structural_class=owner.structural_class if event['kind']=='CHILD_BIRTH' else 'ROOT',
                    **follow(plan,history[i+1:i+25])))
    return dict(rows=rows,groups=event_groups(rows),unknown=unknown,event_counts=dict(events),
                symbols=len(archive['histories']),receipts=sum(map(len,archive['histories'].values())))


def main():
    p=argparse.ArgumentParser()
    for name in ('archive','proof','contract','output'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--natural',type=Path,nargs='+',required=True);a=p.parse_args()
    if a.archive.stat().st_size>96*1024**2:raise ValueError('archive_bound')
    raw=a.archive.read_bytes();archive=json.loads(raw);proof=json.loads(a.proof.read_bytes())
    sha=lambda raw:hashlib.sha256(raw).hexdigest()
    if (not proof['archive_reconstruction_verified'] or proof['archive_file_sha256']!=sha(raw)
            or archive['unavailable'] or not archive['proof']['terminal_head_verified']):
        raise ValueError('verified_archive_required')
    cohorts=[];hashes=[];seen=set()
    for path in a.natural:
        if path.stat().st_size>32*1024**2:raise ValueError('natural_bound')
        data=path.read_bytes();source=json.loads(data);ids={r['candidate'] for r in source['rows']}
        if len(ids)!=len(source['rows']) or ids.intersection(seen):raise ValueError('duplicate_candidate')
        seen.update(ids);cohorts.append(natural(source));hashes.append(sha(data))
    result=dict(cohorts=cohorts,unselected=unselected(archive),natural_source_sha256=hashes,
        source_hashes=dict(archive=sha(raw),proof=sha(a.proof.read_bytes()),contract=sha(a.contract.read_bytes()),
                          hierarchy=sha(Path(h.__file__).read_bytes()),runner=sha(Path(__file__).read_bytes())),
        financial_writes=0,exchange_requests=0,economic_validation=False,threshold_search=False,
        runtime_authority='NONE',execution_authority='NONE',
        scope='DECLARED_CAUSAL_TWO_TURN_CHILD_LABELS_NOT_NATIVE_TRADE_ADMISSION_OR_PROFIT_PROOF')
    with a.output.open('x',encoding='utf-8') as stream:json.dump(result,stream,indent=2)
    print(json.dumps(dict(natural=[{k:v for k,v in c.items() if k!='rows'} for c in cohorts],
        unselected={k:v for k,v in result['unselected'].items() if k!='rows'})))


if __name__=='__main__':main()
