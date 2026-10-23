"""Declared longitudinal two-turn births; historical visibility is an assumption."""
import argparse
from collections import Counter
from datetime import datetime,timezone
from decimal import Decimal as D
import hashlib,json
from itertools import islice
from pathlib import Path
from research_lab.cpc_successor_v1 import impulse_origin_v3 as m
from tools.analyze_successor_historical_price_layer import archives,SYMBOLS,sha
from tools.analyze_successor_impulse_birth_payoff import birth_plan
from tools.analyze_successor_motif_payoff import follow

EXPECTED_OBSERVER='5646fdec38866802a9a2bceef72a99d7741cb9d7304a16ba690960ad0bb265ba'


def analyze_bars(symbol,bars):
    state=m.create(symbol);events=[]
    for index,row in enumerate(bars):
        state=m.advance(state,row,as_of_ms=row['close_time'])
        for side in ('long','short'):
            leg=getattr(state,side)
            if leg is None or leg.first_cross!=row['close_time']:continue
            three=[dict(b,received_at_ms=b['close_time']+1,
                        receipt_origin='HISTORICAL_VISIBLE_AT_CLOSE_ASSUMPTION_NOT_RECEIPT')
                   for b in bars[index-2:index+1]]
            plan=birth_plan(leg,three,2)
            # Bounded 24-bar iterator, not a copy of the remaining year per event.
            result=follow(plan,islice(bars,index+1,index+25))
            month=datetime.fromtimestamp(row['close_time']/1000,timezone.utc).strftime('%Y-%m')
            events.append(dict(symbol=symbol,month=month,origin=m.evidence(state,side)['leg'],**result))
        if index and index%25000==0:
            print(json.dumps(dict(progress_symbol=symbol,bar_index=index,total_bars=len(bars))),flush=True)
    return events


def groups(rows):
    result=[]
    for side in ('all','long','short'):
        selected=[r for r in rows if side=='all' or r['side']==side]
        resolved=[r for r in selected if r['ideal_gross_r'] is not None]
        result.append(dict(side=side,n=len(selected),states=dict(Counter(r['state'] for r in selected)),
            resolved=len(resolved),ideal_mean_r=str(sum((D(r['ideal_gross_r']) for r in resolved),D(0))/len(resolved)) if resolved else None,
            stress_10bp_mean_r=str(sum((D(r['stress_10bp_r']) for r in resolved),D(0))/len(resolved)) if resolved else None))
    return result


def summarize(directory):
    manifest=json.loads((directory/'manifest.json').read_bytes())
    if (manifest['errors'] or not manifest['all_symbols_completed'] or
            [r['symbol'] for r in manifest['results']]!=list(SYMBOLS)):
        raise ValueError('incomplete_declared_symbols')
    rows=[];proof=[];seen=set()
    for item in manifest['results']:
        path=directory/(item['symbol']+'.json')
        if path.stat().st_size>64*1024**2 or sha(path)!=item['sha256']:raise ValueError('result_hash_or_bound')
        result=json.loads(path.read_bytes())
        if result['symbol']!=item['symbol'] or len(result['rows'])!=item['events']:raise ValueError('symbol_count_mismatch')
        for row in result['rows']:
            if row['symbol']!=item['symbol'] or row['event_id'] in seen:raise ValueError('duplicate_or_foreign_event')
            seen.add(row['event_id']);rows.append(row)
        proof.append(dict(symbol=item['symbol'],result_sha256=item['sha256'],archives=result['archive_proof'],input_bars=result['input_bars']))
    partition=[]
    for scope,labels in (('month',sorted({r['month'] for r in rows})),('symbol',list(SYMBOLS))):
        for label in labels:
            for g in groups([r for r in rows if r[scope]==label]):partition.append(dict(scope=scope,label=label,**g))
    return dict(manifest_sha256=sha(directory/'manifest.json'),source_manifest=manifest,
        total_births=len(rows),groups=groups(rows),partitions=partition,proof=proof,
        economic_validation=False,portfolio_simulated=False,book_cost_fills_reconstructed=False,
        runtime_authority='NONE',execution_authority='NONE',financial_writes=0,exchange_requests=0,
        scope='HISTORICAL_TWO_TURN_FIRST_BIRTH_FIXED_2R_120M_CONDITIONAL_PRICE_TOUCH_NOT_NET_PNL')


def main():
    p=argparse.ArgumentParser()
    for key in ('root','contract','output'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    if sha(Path(m.__file__))!=EXPECTED_OBSERVER:raise ValueError('observer_drift')
    dependencies={Path(f.__code__.co_filename).name:Path(f.__code__.co_filename)
                  for f in (archives,birth_plan,follow,m.advance)}
    dependency_hashes={name:sha(path) for name,path in dependencies.items()}
    a.output.mkdir(exist_ok=False);results=[];errors=[]
    for symbol in SYMBOLS:
        try:
            bars,proof=archives(a.root,symbol,'5m');events=analyze_bars(symbol,bars)
            if any(sha(Path(x['path']))!=x['sha256'] for x in proof):raise ValueError('archives_changed_during_replay')
            data=dict(symbol=symbol,archive_proof=proof,input_bars=len(bars),rows=events,
                unknown_pre_prefix_history=True,first_measured_month='2025-02',warmup='TWO_TURNS_OBSERVED_NO_1600H_HOURLY_REQUIREMENT',
                historical_visibility='CLOSE_PLUS_1MS_ASSUMPTION_NOT_RECEIPT_PROOF')
            path=a.output/(symbol+'.json')
            with path.open('x',encoding='utf-8') as stream:json.dump(data,stream,separators=(',',':'))
            results.append(dict(symbol=symbol,sha256=sha(path),events=len(events)))
            print(json.dumps(dict(completed_symbol=symbol,events=len(events))),flush=True)
        except (ValueError,KeyError,TypeError,OSError) as exc:
            errors.append(dict(symbol=symbol,reason=str(exc)));print(json.dumps(errors[-1]),flush=True)
    if sha(Path(m.__file__))!=EXPECTED_OBSERVER:raise ValueError('observer_changed_during_run')
    if {name:sha(path) for name,path in dependencies.items()}!=dependency_hashes:
        raise ValueError('dependency_changed_during_run')
    manifest=dict(results=results,errors=errors,all_symbols_completed=len(results)==len(SYMBOLS),
        observer_sha256=EXPECTED_OBSERVER,implementation_sha256=sha(Path(__file__)),contract_sha256=sha(a.contract),
        dependency_sha256=dependency_hashes,
        threshold_search=False,economic_validation=False,financial_writes=0,exchange_requests=0)
    with (a.output/'manifest.json').open('x') as stream:json.dump(manifest,stream,indent=2)
    if errors:raise SystemExit(1)
    summary=summarize(a.output)
    with (a.output/'summary.json').open('x') as stream:json.dump(summary,stream,indent=2)
    print(json.dumps(dict(summary=str(a.output/'summary.json'),total_births=summary['total_births'],groups=summary['groups'])),flush=True)


if __name__=='__main__':main()
