"""Correct frozen research return arithmetic without replaying market paths."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path

INPUT_SHA='cf6dfc9aa90ecd1295ea33b2f877a9f6d7d4e0a775fbfb4f094550515b69fffd'


def reconcile(source):
    if source['schema_version']!='compression_reclaim_v1_exploratory_replay':
        raise ValueError('legacy_report_required')
    cost=D(str(source['config']['round_trip_cost_pct']))
    groups={};rows=[]
    for split,payload in sorted(source['splits'].items()):
        counts=Counter()
        for event in payload['events']:
            identity=(event['symbol'],event['side'],event['entry_time'])
            counts[identity]+=1
            if event['side'] not in ('long','short'):raise ValueError('invalid_side')
            entry,stop=D(str(event['entry'])),D(str(event['stop']))
            if entry<=0 or stop<=0:raise ValueError('positive_reference_required')
            for target_r,outcome in sorted(event['outcomes'].items()):
                legacy=D(str(outcome['gross_pct']));net=D(str(outcome['net_pct']))
                if not legacy.is_finite() or abs(legacy-cost-net)>D('1e-12'):
                    raise ValueError('legacy_cash_identity')
                sign=D(1 if event['side']=='long' else -1)
                reason=outcome['exit_reason']
                if reason in ('target','stop'):
                    price=stop if reason=='stop' else entry+sign*D(target_r)*abs(entry-stop)
                    old_expected=((price/entry-1) if sign>0 else (entry/price-1))*100
                    if abs(old_expected-legacy)>D('1e-10'):
                        raise ValueError('original_geometry_and_return_mismatch')
                    corrected=sign*(price-entry)/entry*100
                    basis='ORIGINAL_GEOMETRY_REFERENCE_NOT_FILL'
                elif reason=='horizon':
                    if legacy<=-100:raise ValueError('invalid_positive_exit_inverse_return')
                    corrected=legacy if sign>0 else legacy/(1+legacy/100)
                    basis='ALGEBRA_FROM_STORED_ROUNDED_RETURN_RAW_HORIZON_EXIT_NOT_RETAINED'
                else:raise ValueError('unknown_legacy_exit_reason')
                if event['side']=='long' and abs(corrected-legacy)>D('1e-10'):
                    raise ValueError('long_return_unexpected_change')
                if event['side']=='short' and corrected>legacy+D('1e-10'):
                    raise ValueError('inverse_optimism_identity')
                rows.append(dict(split=split,symbol=event['symbol'],side=event['side'],
                    entry_time=event['entry_time'],target_r=target_r,exit_reason=reason,
                    legacy_gross_pct=str(legacy),corrected_gross_pct=str(corrected),
                    legacy_net_pct=str(net),corrected_net_pct=str(corrected-cost),
                    correction_basis=basis))
        if any(n!=1 for n in counts.values()):raise ValueError('duplicate_frozen_episode')
        for target in ('1.0','1.5','2.0'):
            group=[r for r in rows if r['split']==split and r['target_r']==target]
            if len(group)!=payload['metrics'][target]['n']:raise ValueError('complete_target_population')
            groups[split+':'+target]=dict(n=len(group),sides=dict(Counter(r['side'] for r in group)),
                legacy_mean_gross_pct=str(sum((D(r['legacy_gross_pct']) for r in group),D(0))/len(group)),
                corrected_mean_gross_pct=str(sum((D(r['corrected_gross_pct']) for r in group),D(0))/len(group)),
                legacy_mean_net_pct=str(sum((D(r['legacy_net_pct']) for r in group),D(0))/len(group)),
                corrected_mean_net_pct=str(sum((D(r['corrected_net_pct']) for r in group),D(0))/len(group)))
    return dict(schema_version='CompressionLinearReturnCorrectionV1',groups=groups,rows=rows,
                path_selection_replayed=False,parameters_changed=False,old_report_rewritten=False,
                strategy_reopened=False,economic_promotion=False,exchange_requests=0,
                runtime_changes=0,financial_writes=0)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    raw=args.input.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=INPUT_SHA:raise ValueError('frozen_report_pin')
    result=reconcile(json.loads(raw));result['input_sha256']=INPUT_SHA
    with args.output.open('x') as handle:json.dump(result,handle,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'},sort_keys=True))


if __name__=='__main__':main()
