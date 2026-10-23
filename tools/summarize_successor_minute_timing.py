"""Full declared-population timing summary, not portfolio/actual cash performance."""
import argparse
from collections import Counter,defaultdict
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
from statistics import fmean


def summarize_rows(rows):
    groups=defaultdict(list);pairs=defaultdict(list);coverage=defaultdict(Counter);joint=defaultdict(list)
    for r in rows:
        if r['arm_state']!='ARMED':
            coverage[r['side']][r['arm_state']]+=1;continue
        side=r['side'];branches=r['branches']
        coverage[side]['ARMED']+=1
        month=datetime.fromtimestamp(r['decision_time']/1000,timezone.utc).strftime('%Y-%m')
        for branch,b in branches.items():
            for scope in ('ALL',month):groups[(scope,side,branch)].append(b)
        a,w,b=(branches[k] for k in ('MINUTE','WAIT_SAME_STOP','LEGACY5M'))
        ac=a['plan'] is not None;bc=b['plan'] is not None
        category='MINUTE_AND_LEGACY' if ac and bc else 'MINUTE_ONLY' if ac else 'LEGACY_ONLY' if bc else 'NEITHER'
        coverage[side][category]+=1
        for branch,v in branches.items():joint[(side,category,branch)].append(v)
        if ac and w['plan'] is not None:
            delay=w['plan']['signal_close']-a['plan']['signal_close']
            if not 0<=delay<=240000 or w['plan']['stop']!=a['plan']['stop']:raise ValueError('controlled_wait_identity')
            if a['path']['stress_bp'] is not None and w['path']['stress_bp'] is not None:
                pairs[(side,'SAME_TIME' if delay==0 else 'WAIT_1_TO_4_MIN')].append((a,w))
    results=[]
    for (scope,side,branch),rs in sorted(groups.items()):
        entries=[b for b in rs if b['plan'] is not None];known=[b for b in entries if b['path']['stress_bp'] is not None]
        results.append(dict(month=scope,side=side,branch=branch,arms=len(rs),entries=len(entries),known=len(known),
            unknown=len(entries)-len(known),source_states=dict(Counter(b['source_state']['state'] for b in rs)),
            path_states=dict(Counter(b['path']['state'] for b in rs)),
            gross_price_bp_mean=fmean(b['path']['gross_bp'] for b in known) if known else None,
            stressed_price_bp_mean=fmean(b['path']['stress_bp'] for b in known) if known else None,
            exits_by_parent_five_close=sum(b['path']['exit_close'] is not None
                and b['path']['exit_close']<=((b['plan']['signal_close']//300000)+1)*300000-1 for b in known)
                if branch=='MINUTE' else None))
    paired=[]
    for (side,clock),rs in sorted(pairs.items()):
        paired.append(dict(side=side,clock=clock,n=len(rs),
            early_mean_bp=fmean(a['path']['stress_bp'] for a,w in rs),
            wait_mean_bp=fmean(w['path']['stress_bp'] for a,w in rs),
            early_minus_wait_mean_bp=fmean(a['path']['stress_bp']-w['path']['stress_bp'] for a,w in rs),
            early_states=dict(Counter(a['path']['state'] for a,w in rs)),wait_states=dict(Counter(w['path']['state'] for a,w in rs))))
    joint_results=[]
    for (side,category,branch),rs in sorted(joint.items()):
        entered=[b for b in rs if b['plan'] is not None];known=[b for b in entered if b['path']['stress_bp'] is not None]
        joint_results.append(dict(side=side,category=category,branch=branch,arms=len(rs),entries=len(entered),known=len(known),
            unknown=len(entered)-len(known),path_states=dict(Counter(b['path']['state'] for b in rs)),
            stressed_price_bp_mean=fmean(b['path']['stress_bp'] for b in known) if known else None))
    return dict(groups=results,paired_controlled_wait=paired,joint_branches=joint_results,coverage={k:dict(v) for k,v in coverage.items()})


def main():
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    raw=(a.directory/'manifest.json').read_bytes();manifest=json.loads(raw)
    if not manifest['all_symbols_complete'] or len(manifest['results'])!=10:raise ValueError('full_ten_required')
    rows=[];files=[];seen=set()
    for item in manifest['results']:
        path=a.directory/(item['symbol']+'.json');body=path.read_bytes()
        if len(body)>64*1024**2 or hashlib.sha256(body).hexdigest()!=item['sha256']:raise ValueError('symbol_pin_or_bound')
        r=json.loads(body)
        if r['symbol']!=item['symbol'] or len(r['rows'])!=item['arms']:raise ValueError('symbol_count')
        for row in r['rows']:
            key=(row['symbol'],row['side'],row['decision_time'])
            if key in seen:raise ValueError('duplicate_arm')
            seen.add(key);rows.append(row)
        files.append(item)
    result=dict(summarize_rows(rows),arms=len(rows),files=files,manifest_sha256=hashlib.sha256(raw).hexdigest(),
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        runtime_authority='NONE',economic_validation=False,portfolio_simulated=False,observed_exchange_costs=False,
        untouched_holdout=False,exchange_requests=0,financial_writes=0)
    with a.output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps(dict(arms=len(rows),groups=[g for g in result['groups'] if g['month']=='ALL'],
        pairs=result['paired_controlled_wait'],coverage=result['coverage'])))


if __name__=='__main__':main()
