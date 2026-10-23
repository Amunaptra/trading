"""Pinned stop-or-horizon payoff diagnostic; no execution authority."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal as D
import json
from pathlib import Path
from tools.analyze_successor_historical_directional_first_passage import MANIFEST_SHA, first_observations
from tools.analyze_successor_historical_price_layer import archives, path_states, sha, FIVE, SYMBOLS, EXPECTED


def policy_path(bars, index, row, capped):
    sign = D(1 if row['side'] == 'long' else -1)
    if row['side'] not in ('long', 'short'): raise ValueError('side')
    entry, stop, target = (D(str(row[k])) for k in ('reference', 'stop', 'target'))
    risk = sign * (entry-stop)
    if risk <= 0 or sign*(target-entry) <= 0: raise ValueError('geometry')
    clock = row['signal_close_time']
    if bars[index]['close_time'] != clock: raise ValueError('signal_clock')
    for step in range(1, 289):
        if index+step >= len(bars): return dict(state='RIGHT_CENSORED', r=None)
        bar = bars[index+step]
        if bar['close_time'] != clock+step*FIVE: raise ValueError('path_gap')
        op, high, low, close = (D(str(bar[k])) for k in ('open', 'high', 'low', 'close'))
        sl = low <= stop if sign > 0 else high >= stop
        tp = capped and (high >= target if sign > 0 else low <= target)
        if sl or tp:
            gap = sign*(op-stop) <= 0 or (capped and sign*(op-target) >= 0)
            state = ('OPEN_GAP_TOUCH_NOT_FILL' if gap else 'SAME_BAR_BOTH_AMBIGUOUS'
                     if sl and tp else 'STOP_FIRST' if sl else 'TARGET_FIRST')
            result = None if gap or sl and tp else str(D(-1) if sl else sign*(target-entry)/risk)
            return dict(state=state, r=result, exit_close_time=bar['close_time'])
        if step == 288:
            return dict(state='HORIZON_MARK', r=str(sign*(close-entry)/risk), exit_close_time=bar['close_time'])


def summarize(rows):
    paired = [r for r in rows if r['capped']['r'] is not None and r['uncapped']['r'] is not None]
    out = dict(denominator=len(rows), common_known=len(paired),
               capped_states=dict(Counter(r['capped']['state'] for r in rows)),
               uncapped_states=dict(Counter(r['uncapped']['state'] for r in rows)))
    for policy in ('capped', 'uncapped'):
        values = sorted((D(r[policy]['r']) for r in paired), reverse=True)
        total = sum(values, D(0))
        top = sum(values[:10], D(0))
        out[policy] = dict(ideal_sum_r=str(total), ideal_mean_r=str(total/len(values)) if values else None,
                          largest_r=str(values[0]) if values else None, top10_sum_r=str(top),
                          sum_without_top10_r=str(total-top), positive_count=sum(v>0 for v in values))
    return out


def analyze(root, baseline):
    if sha(baseline/'manifest.json') != MANIFEST_SHA: raise ValueError('manifest')
    manifest = json.loads((baseline/'manifest.json').read_bytes())
    if manifest['errors'] or not manifest['all_declared_symbols_completed'] or manifest['source_hashes'] != EXPECTED:
        raise ValueError('baseline_contract')
    if {i['symbol'] for i in manifest['results']} != set(SYMBOLS): raise ValueError('symbols')
    if {k:sha(root/k) for k in EXPECTED} != EXPECTED: raise ValueError('source_drift')
    rows=[]; proofs=[]; raw=0; groups=defaultdict(list)
    for item in manifest['results']:
        file=baseline/(item['symbol']+'.json')
        if sha(file) != item['sha256']: raise ValueError('candidate_hash')
        source=json.loads(file.read_bytes()); raw+=len(source['rows'])
        if len(source['rows']) != item['structural_candidates']: raise ValueError('candidate_count')
        bars, proof=archives(root,item['symbol'],'5m')
        if proof != [p for p in source['archive_proof'] if '/5m/' in p['path']]: raise ValueError('archive_conflict')
        clocks={b['close_time']:i for i,b in enumerate(bars)}
        selected=first_observations(source['rows'])
        for row in selected:
            if row['symbol'] != item['symbol']: raise ValueError('symbol_conflict')
            i=clocks[row['signal_close_time']]
            if path_states(bars,i,dict(signal_reference=row['reference'],stop_price=row['stop'],target_price=row['target'],side=row['side'])) != row['paths']:
                raise ValueError('original_path_mismatch')
            measured=dict(row,capped=policy_path(bars,i,row,True),uncapped=policy_path(bars,i,row,False))
            rows.append(measured)
            month=datetime.fromtimestamp(row['signal_close_time']/1000,timezone.utc).strftime('%Y-%m')
            for scope,label in (('overall','ALL'),('month',month),('symbol',row['symbol'])):
                groups[(scope,label,row['side'])].append(measured)
        proofs.append(dict(symbol=item['symbol'],baseline_sha256=item['sha256'],first_count=len(selected),archive_proof=proof))
        print(json.dumps(dict(symbol=item['symbol'],completed=True,first_count=len(selected))),flush=True)
    if raw != 7884 or len(rows) != 6401: raise ValueError('population')
    if {k:sha(root/k) for k in EXPECTED} != EXPECTED: raise ValueError('source_changed')
    return dict(rows=rows,proofs=proofs,raw_count=raw,first_count=len(rows),baseline_manifest_sha256=MANIFEST_SHA,
                source_hashes=EXPECTED,groups=[dict(scope=k[0],label=k[1],side=k[2],**summarize(v)) for k,v in sorted(groups.items())],
                interpretation='IDEAL_PUBLIC_PRICE_MARKS_NOT_FILLS_OR_PORTFOLIO',independent_observations=False,
                threshold_search=False,untouched_holdout=False,economic_validation=False,policy_promoted=False,
                exchange_requests=0,financial_writes=0)


def main():
    p=argparse.ArgumentParser()
    for key in ('root','baseline','contract','output'): p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    if a.output.exists(): raise ValueError('immutable_output_exists')
    result=analyze(a.root,a.baseline)
    result.update(contract_sha256=sha(a.contract),implementation_sha256=sha(Path(__file__)))
    with a.output.open('x',encoding='utf-8') as f: json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps(dict(sha256=sha(a.output),groups=[g for g in result['groups'] if g['scope']=='overall'])),flush=True)


if __name__=='__main__': main()
