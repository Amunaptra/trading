"""One symmetric diagnostic on pinned native first observations, never orders."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from tools.analyze_successor_historical_price_layer import (
    archives, path_states, sha, FIVE, SYMBOLS, EXPECTED)

MANIFEST_SHA = '280ee3242da6af4b9fa8f1df52dc5315d866f6d8398746e7237aaa77dc6b6b35'


def symmetric_paths(bars, index, row):
    side = row['side']
    if side not in ('long', 'short'): raise ValueError('invalid_side')
    sign = D(1 if side == 'long' else -1)
    entry, stop = D(str(row['reference'])), D(str(row['stop']))
    distance = sign*(entry-stop); target = entry+sign*distance
    if not all(x.is_finite() and x>0 for x in (entry, stop, distance, target)):
        raise ValueError('positive_symmetric_geometry_required')
    if bars[index]['close_time'] != row['signal_close_time']:
        raise ValueError('signal_clock_mismatch')
    state = 'NO_TOUCH'; result = {}; clock = bars[index]['close_time']
    for step in range(1, 289):
        if state == 'NO_TOUCH':
            if index+step >= len(bars): state = 'RIGHT_CENSORED'
            else:
                bar = bars[index+step]
                if bar['close_time'] != clock+step*FIVE: raise ValueError('path_gap')
                op, high, low = (D(str(bar[k])) for k in ('open', 'high', 'low'))
                sl = low<=stop if sign>0 else high>=stop
                tp = high>=target if sign>0 else low<=target
                if sl or tp:
                    lower, upper = sorted((stop,target))
                    state = ('OPEN_GAP_TOUCH_NOT_FILL' if op<=lower or op>=upper else
                             'SAME_BAR_BOTH_AMBIGUOUS' if sl and tp else
                             'STOP_FIRST' if sl else 'TARGET_FIRST')
        if step in (24,288): result[str(step*5)] = state
    return dict(paths=result, symmetric_target=str(target), symmetric_distance=str(distance))


def first_observations(rows):
    seen=set(); result=[]
    for row in sorted(rows,key=lambda r:r['signal_close_time']):
        identity=(row['symbol'],row['side'],row['decision_time'])
        if identity not in seen: result.append(row);seen.add(identity)
    return result


def analyze(root, baseline):
    if sha(baseline/'manifest.json') != MANIFEST_SHA: raise ValueError('pinned_manifest_required')
    manifest=json.loads((baseline/'manifest.json').read_bytes())
    if (manifest['errors'] or not manifest['all_declared_symbols_completed']
            or manifest['source_hashes']!=EXPECTED
            or {r['symbol'] for r in manifest['results']}!=set(SYMBOLS)):
        raise ValueError('full_native_manifest_required')
    if {k:sha(root/k) for k in EXPECTED}!=EXPECTED: raise ValueError('native_source_drift')
    grouped=defaultdict(Counter); rows=[]; proofs=[]; raw_count=0
    for item in manifest['results']:
        file=baseline/(item['symbol']+'.json')
        if sha(file)!=item['sha256'] or file.stat().st_size>64*1024**2: raise ValueError('baseline_candidate_hash')
        source=json.loads(file.read_bytes());raw_count+=len(source['rows'])
        if len(source['rows'])!=item['structural_candidates']: raise ValueError('baseline_count')
        bars, archive_proof=archives(root,item['symbol'],'5m')
        old_proof=[p for p in source['archive_proof'] if '/5m/' in p['path']]
        if archive_proof!=old_proof: raise ValueError('baseline_archive_hash_conflict')
        clocks={b['close_time']:i for i,b in enumerate(bars)}
        selected=first_observations(source['rows'])
        for row in selected:
            if row['symbol']!=item['symbol']: raise ValueError('candidate_symbol_conflict')
            i=clocks[row['signal_close_time']]
            # First validate the previously measured native 2R-like source path.
            old=path_states(bars,i,dict(signal_reference=row['reference'],stop_price=row['stop'],
                                      target_price=row['target'],side=row['side']))
            if old!=row['paths']: raise ValueError('native_path_reproduction_mismatch')
            new=symmetric_paths(bars,i,row)
            measured=dict(row, **{'symmetric_paths':new['paths'],
                'symmetric_target':new['symmetric_target'],'symmetric_distance':new['symmetric_distance']})
            rows.append(measured)
            month=datetime.fromtimestamp(row['signal_close_time']/1000,timezone.utc).strftime('%Y-%m')
            for minutes,state in new['paths'].items():
                for scope,label in (('overall','ALL'),('month',month),('symbol',row['symbol']),('route',row['route'])):
                    grouped[(scope,label,row['side'],int(minutes))][state]+=1
        proofs.append(dict(symbol=item['symbol'],baseline_sha256=item['sha256'],raw_count=len(source['rows']),
                           first_count=len(selected),archive_proof=archive_proof))
        print(json.dumps(dict(symbol=item['symbol'],completed=True,first_count=len(selected))),flush=True)
    if raw_count!=7884 or len(rows)!=6401: raise ValueError('full_frozen_population_required')
    if {k:sha(root/k) for k in EXPECTED}!=EXPECTED: raise ValueError('native_source_changed')
    groups=[]
    for key,counts in sorted(grouped.items()):
        wins,losses=counts['TARGET_FIRST'],counts['STOP_FIRST']
        groups.append(dict(scope=key[0],label=key[1],side=key[2],minutes=key[3],counts=dict(counts),
            denominator=sum(counts.values()),resolved_count=wins+losses,
            resolved_favorable_touch_share=str(D(wins)/D(wins+losses)) if wins+losses else None,
            resolved_symmetric_touch_balance=wins-losses))
    return dict(rows=rows,groups=groups,proofs=proofs,raw_count=raw_count,first_count=len(rows),
        baseline_manifest_sha256=MANIFEST_SHA,source_hashes=EXPECTED,
        interpretation='PUBLIC_REFERENCE_UNROUNDED_NATIVE_STOP_FIRST_PASSAGE_NOT_DEMO_EXECUTION',
        threshold_search=False,portfolio_simulated=False,economic_validation=False,
        native_source_changed=False,exchange_requests=0,financial_writes=0,
        independent_observations=False,untouched_holdout=False,policy_promoted=False)


def main():
    p=argparse.ArgumentParser()
    for key in ('root','baseline','contract','output'): p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    if a.output.exists(): raise ValueError('immutable_output_exists')
    result=analyze(a.root,a.baseline)
    result.update(contract_sha256=sha(a.contract),implementation_sha256=sha(Path(__file__)))
    with a.output.open('x',encoding='utf-8') as f: json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps(dict(first_count=result['first_count'],sha256=sha(a.output),
                          groups=[g for g in result['groups'] if g['scope']=='overall'])),flush=True)


if __name__=='__main__':main()
