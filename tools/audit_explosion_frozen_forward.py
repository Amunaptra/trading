"""Strict cold replay of existing predeclared variants, never a new optimization."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import statistics
import sys


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_lane(root,lane):
    directory=root/'data_lake/research/cpc_explosion_target_path_v1'/lane
    files=sorted(directory.glob('date=*.jsonl'))
    if len(files)!=6:raise ValueError('six_frozen_partitions_required')
    rows={};proof={}
    for path in files:
        raw=path.read_bytes()
        if len(raw)>8*1024**2:raise ValueError('partition_bound')
        proof[str(path.relative_to(root)).replace('\\','/')]=hashlib.sha256(raw).hexdigest()
        for line in raw.splitlines():
            if not line.strip():continue
            if len(line)>128*1024:raise ValueError('row_bound')
            row=json.loads(line);identity=row['hypothesis_id']
            if not isinstance(identity,str) or identity in rows:raise ValueError('duplicate_or_invalid_identity')
            if row.get('runtime_authority')!='NONE' or row.get('execution_authority')!='NONE' or row.get('eligible_for_execution') is not False:
                raise ValueError('research_authority_invalid')
            rows[identity]=row
        if sha(path)!=proof[str(path.relative_to(root)).replace('\\','/')]:raise ValueError('source_changed')
    return rows,proof


def audit(root):
    from research_lab.alpha_program_v1 import cpc_explosion_v2_experiment_matrix as matrix
    h,hproof=read_lane(root,'hypotheses');o,oproof=read_lane(root,'outcomes')
    if set(o)-set(h):raise ValueError('orphan_outcome')
    for key,out in o.items():
        hyp=h[key]
        if any(out[k]!=hyp[k] for k in ('symbol','direction','episode_id','geometry_version')):
            raise ValueError('outcome_owner_mismatch')
        if out['known_at_ms']<hyp['frozen_at_ms']:raise ValueError('outcome_precedes_entry_freeze')
    cfg=root/'research_lab/config/cpc_explosion_v2_experiments_v1.json'
    manifest=matrix.load_manifest(cfg)
    if len(manifest['candidates'])!=3:raise ValueError('three_declared_candidates_required')
    known=max([v['known_at_ms'] for v in o.values()]+[v['frozen_at_ms'] for v in h.values()])
    candidates=[];summary=[]
    for candidate in manifest['candidates']:
        payload=matrix._evaluate_candidate(candidate,h.values(),o,manifest['selection_gates'],known)
        candidates.append(payload)
        rows=matrix._rows(h.values(),o,candidate)
        for role in ('FRESH','EXTENDED','MATURE'):
            for side in ('long','short'):
                selected=[v for v in rows if v['scope']=='FORWARD_FROZEN' and v['role']==role and v['direction']==side]
                ready=[v for v in selected if v['cost_ready']]
                bucket=payload['cohorts'].get('FORWARD_FROZEN',{}).get(role,{}).get(side,{})
                summary.append(dict(experiment=candidate['experiment_id'],role=role,side=side,
                    all_decided=bucket.get('decided'),all_gross_r=bucket.get('gross_expectancy_r'),
                    cost_ready_n=len(ready),cost_ready_gross_r=statistics.fmean(v['gross'] for v in ready) if ready else None,
                    cost_ready_stress_r=statistics.fmean(v['net_r'] for v in ready) if ready else None,
                    gates=bucket.get('gates')))
    return dict(hypotheses=len(h),terminal_outcomes=len(o),unresolved=len(set(h)-set(o)),
        terminal_states=dict(Counter(v['state'] for v in o.values())),as_of_retained_evidence=known,
        source_hashes={**hproof,**oproof,'research_lab/config/cpc_explosion_v2_experiments_v1.json':sha(cfg)},
        candidates=candidates,summary=summary,exchange_requests=0,financial_writes=0,
        economic_validation=False,collection_restarted=False,
        scope='ARCHIVED_PREDECLARED_FORWARD_PRICE_PATHS_NOT_CURRENT_MARKET_OR_EXECUTED_PNL',
        blind_prefix_retained=True,implementation_sha256=sha(Path(__file__)))


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--impl-root',type=Path,required=True);a=p.parse_args()
    sys.path.insert(0,str(a.impl_root))
    r=audit(a.root)
    with a.output.open('x',encoding='utf-8') as f:json.dump(r,f,indent=2)
    print(json.dumps(dict(hypotheses=r['hypotheses'],outcomes=r['terminal_outcomes'],report_sha256=sha(a.output),
        forward_summary=[{k:v for k,v in s.items() if k!='gates'} for s in r['summary'] if s['role']!='MATURE'])))


if __name__=='__main__':main()
