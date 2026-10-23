"""Full saved-flow/OI/path replay plus context-gap canonicalizer replay."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import unittest

from tools.analyze_successor_joint_participation import identity,join
from research_lab.alpha_program_v1.cpc_feature_snapshot import _bars


def main():
    p=argparse.ArgumentParser()
    for name in ('result','source','oi','gaps','output'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();raw={name:getattr(a,name).read_bytes() for name in ('result','source','oi','gaps')}
    d={name:json.loads(value) for name,value in raw.items()}
    result=d['result'];flows={identity(row):dict(selected=row['flow'].get('selected_receipt'),
        conflicts=row['flow'].get('conflicts',[])) for row in result['rows']}
    measured=join(d['source'],d['oi'],flows)
    if measured['rows']!=result['rows'] or measured['flow_states']!=result['flow_states']:
        raise ValueError('flow_or_original_population_replay')
    deltas=[]
    if len(measured['groups'])!=len(result['groups']):raise ValueError('groups')
    for index,(left,right) in enumerate(zip(measured['groups'],result['groups'])):
        for key in left:
            if left[key]==right[key]:continue
            if key!='mean_signed_fraction' or not math.isclose(left[key],right[key],abs_tol=1e-12,rel_tol=1e-12):
                raise ValueError('group_replay:'+key)
            deltas.append(dict(group=index,key=key,absolute_delta=abs(left[key]-right[key])))
    gaps=d['gaps'];checks=[]
    for row in gaps['rows']:
        bars,conflicts=_bars(row['raw_rows'],row['symbol'],gaps['decision_time'],gaps['captured_at_ms'])
        if len(bars)!=row['canonical_bars'] or conflicts!=row['conflicts']:raise ValueError('gap_canonicalizer')
        expected=set(range(gaps['expected_start'],gaps['decision_time']+1,3600000))
        missing=expected-{bar['close_time'] for bar in bars}
        if len(missing)!=row['missing_count']:raise ValueError('gap_clock')
        checks.append(dict(symbol=row['symbol'],bars=len(bars),conflicts=len(conflicts),missing=len(missing)))
    suite=unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_joint_participation')
    tested=unittest.TextTestRunner(verbosity=1).run(suite)
    if not tested.wasSuccessful():raise SystemExit(1)
    proof=dict(input_hashes={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()},
        all_original_controls=len(measured['rows']),all_rows_exact=True,groups_equal_with_statistical_1e_12_only=True,
        statistical_float_deltas=deltas,canonical_gaps_replayed=checks,tests=tested.testsRun,
        independent_raw_oi_or_cache_replay=False,financial_writes=0,request_count=0,economic_validation=False)
    with a.output.open('x',encoding='utf-8') as out:json.dump(proof,out,sort_keys=True,indent=2)
    print(json.dumps(proof))


if __name__=='__main__':main()
