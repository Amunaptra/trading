"""Rebuild inventory identity/counts and actual lineage from exported controls."""
import argparse,hashlib,json
from collections import Counter
from pathlib import Path
from tools.analyze_successor_market_component import SOURCES
from research_lab.cpc_successor_v1.signal_plan_v2 import candidate_identity

def main():
    p=argparse.ArgumentParser();p.add_argument('--inventory',type=Path,required=True);p.add_argument('--reports',type=Path,required=True);a=p.parse_args()
    if a.inventory.stat().st_size>512*1024**2:raise ValueError('inventory_size_bound')
    r=json.loads(a.inventory.read_bytes());actual=[]
    for name,(count,h) in SOURCES.items():
        raw=(a.reports/name).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=h:raise ValueError('actual_source_hash')
        rows=json.loads(raw)['rows']
        if len(rows)!=count:raise ValueError('actual_count')
        actual.extend(rows)
    clocks={x['pattern']['work_close_time'] for x in actual}
    if r['scope']!='SAME_CLOCK_CONTROLS_FOR_FROZEN_ACTUAL170' or len(actual)!=170:raise ValueError('scope')
    index={};keys=set();statuses=Counter();observed=Counter()
    for x in r['patterns']:
        if x['close_time'] not in clocks or x['candidate_id']!=candidate_identity(x['symbol'],x['side'],x['close_time']):raise ValueError('control_identity')
        k=(x['candidate_id'],json.dumps(x['versions'],sort_keys=True))
        if k in keys:raise ValueError('duplicate_control')
        keys.add(k);index.setdefault(x['candidate_id'],[]).append(x)
        status=x['side']+'_'+x['result']['status'];statuses[status]+=1
        if x['result'].get('pattern_observed') is True:observed[status]+=1
    if dict(statuses)!=r['status_counts'] or dict(observed)!=r['pattern_observed_counts']:raise ValueError('count_replay')
    matches=[]
    for row in actual:
        candidates=index.get(row['candidate'],[]);exact=[x for x in candidates if x['result']==row['pattern']]
        matches.append(dict(candidate=row['candidate'],symbol=row['symbol'],side=row['side'],outcome=row['outcome'],identity_matches=len(candidates),exact_original_pattern_matches=len(exact),quality='EXACT_NATIVE_SOURCE' if len(exact)==1 else 'UNKNOWN_OR_AMBIGUOUS'))
    if matches!=r['actual_lineage'] or dict(Counter(x['quality'] for x in matches))!=r['actual_lineage_quality']:raise ValueError('actual_full_lineage_replay')
    print(json.dumps(dict(identity_and_counts_replayed=True,full_actual_lineage_equal=True,controls=len(keys),quality=r['actual_lineage_quality'],sha256=hashlib.sha256(a.inventory.read_bytes()).hexdigest())))

if __name__=='__main__':main()
