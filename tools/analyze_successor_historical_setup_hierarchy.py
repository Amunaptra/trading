"""All declared longitudinal parent/child births, fixed diagnostic geometry."""
import argparse
from collections import Counter
from datetime import datetime,timezone
from decimal import Decimal as D
import hashlib,json
from itertools import islice
from pathlib import Path
from research_lab.cpc_successor_v1 import setup_hierarchy_v3 as h
from tools.analyze_successor_historical_price_layer import archives,SYMBOLS,sha
from tools.analyze_successor_impulse_birth_payoff import birth_plan
from tools.analyze_successor_motif_payoff import follow


def analyze_bars(symbol,bars):
    state=h.create(symbol);rows=[]
    for index,bar in enumerate(bars):
        state=h.advance(state,bar,as_of_ms=bar['close_time'])
        for event in state.events:
            if event['kind'] not in ('PARENT_BIRTH','CHILD_BIRTH'):continue
            owner=getattr(state.parent,event['side']) if event['kind']=='PARENT_BIRTH' else getattr(state,event['side']+'_child')
            three=[dict(b,received_at_ms=b['close_time']+1,
                        receipt_origin='HISTORICAL_VISIBLE_AT_CLOSE_ASSUMPTION_NOT_RECEIPT')
                   for b in bars[index-2:index+1]]
            plan=birth_plan(owner,three,2)
            outcome=follow(plan,islice(bars,index+1,index+25))
            rows.append(dict(symbol=symbol,month=datetime.fromtimestamp(bar['close_time']/1000,timezone.utc).strftime('%Y-%m'),
                event_kind=event['kind'],structural_class=owner.structural_class if event['kind']=='CHILD_BIRTH' else 'ROOT',
                owner=event['owner'],**outcome))
        if index and index%25000==0:
            print(json.dumps(dict(progress_symbol=symbol,index=index,bars=len(bars))),flush=True)
    return rows


def accumulate(groups,row):
    if row['side'] not in ('long','short') or row['event_kind'] not in ('PARENT_BIRTH','CHILD_BIRTH'):
        raise ValueError('event_identity_invalid')
    for scope,label in (('overall','ALL'),('month',row['month']),('symbol',row['symbol'])):
        for cls in ('all',row['structural_class']):
            for side in ('all',row['side']):
                key=(scope,label,row['event_kind'],cls,side)
                g=groups.setdefault(key,dict(n=0,states=Counter(),resolved=0,gross=D(0),stress=D(0)))
                g['n']+=1;g['states'][row['state']]+=1
                if row['ideal_gross_r'] is not None:
                    g['resolved']+=1;g['gross']+=D(row['ideal_gross_r']);g['stress']+=D(row['stress_10bp_r'])


def format_groups(groups):
    return [dict(scope=k[0],label=k[1],kind=k[2],structural_class=k[3],side=k[4],n=g['n'],
        states=dict(g['states']),resolved=g['resolved'],
        ideal_mean_r=str(g['gross']/g['resolved']) if g['resolved'] else None,
        stress_10bp_mean_r=str(g['stress']/g['resolved']) if g['resolved'] else None)
        for k,g in sorted(groups.items())]


def summarize(directory):
    manifest=json.loads((directory/'manifest.json').read_bytes())
    if manifest['errors'] or not manifest['all_symbols_completed'] or [r['symbol'] for r in manifest['results']]!=list(SYMBOLS):
        raise ValueError('incomplete_declared_run')
    groups={};seen=set();proof=[];total=0
    for item in manifest['results']:
        path=directory/(item['symbol']+'.json')
        if path.stat().st_size>64*1024**2 or sha(path)!=item['sha256']:raise ValueError('result_hash_or_bound')
        result=json.loads(path.read_bytes())
        if result['symbol']!=item['symbol'] or len(result['rows'])!=item['events']:raise ValueError('result_owner_or_count')
        for row in result['rows']:
            if row['symbol']!=item['symbol'] or row['event_id'] in seen:raise ValueError('duplicate_or_foreign_event')
            seen.add(row['event_id']);total+=1;accumulate(groups,row)
        proof.append(dict(symbol=item['symbol'],result_sha256=item['sha256'],archives=result['archive_proof'],
                          input_bars=result['input_bars'],parent_rows_preserved=result['parent_rows_preserved']))
    return dict(source_manifest=manifest,manifest_sha256=sha(directory/'manifest.json'),total_events=total,
        groups=format_groups(groups),proof=proof,economic_validation=False,threshold_search=False,
        financial_writes=0,exchange_requests=0,runtime_authority='NONE',execution_authority='NONE',
        scope='HISTORICAL_PARENT_CHILD_PRICE_TOUCH_WITH_ASSUMED_VISIBILITY_NOT_NATIVE_ENTRY_OR_NET_PNL')


def main():
    p=argparse.ArgumentParser()
    for key in ('root','baseline','contract','output'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args();a.output.mkdir(exist_ok=False)
    deps={Path(f.__code__.co_filename).name:Path(f.__code__.co_filename) for f in (archives,birth_plan,follow,h.advance,h.root.advance)}
    before={k:sha(v) for k,v in deps.items()}
    baseline=json.loads((a.baseline/'manifest.json').read_bytes())
    if baseline['errors'] or not baseline['all_symbols_completed']:raise ValueError('complete_root_baseline_required')
    baseline_index={r['symbol']:r for r in baseline['results']};results=[];errors=[]
    for symbol in SYMBOLS:
        try:
            old_path=a.baseline/(symbol+'.json')
            if sha(old_path)!=baseline_index[symbol]['sha256']:raise ValueError('baseline_hash')
            old=json.loads(old_path.read_bytes());bars,archive_proof=archives(a.root,symbol,'5m')
            if archive_proof!=old['archive_proof']:raise ValueError('baseline_archive_mismatch')
            rows=analyze_bars(symbol,bars);parents={r['event_id']:r for r in rows if r['event_kind']=='PARENT_BIRTH'}
            if len(parents)!=len(old['rows']):raise ValueError('parent_population_changed')
            for parent in old['rows']:
                observed=parents[parent['event_id']]
                if any((observed['owner'] if k=='origin' else observed[k])!=v for k,v in parent.items()):
                    raise ValueError('parent_plan_or_path_changed')
            if any(sha(Path(ref['path']))!=ref['sha256'] for ref in archive_proof):raise ValueError('archive_changed')
            data=dict(symbol=symbol,rows=rows,archive_proof=archive_proof,input_bars=len(bars),
                      parent_rows_preserved=len(parents),unknown_pre_prefix_history=True,
                      context_supersession_is_trade_exit=False,historical_visibility='CLOSE_PLUS_1MS_ASSUMED_NOT_RECEIPT')
            path=a.output/(symbol+'.json')
            with path.open('x') as f:json.dump(data,f,separators=(',',':'))
            results.append(dict(symbol=symbol,events=len(rows),sha256=sha(path)))
            print(json.dumps(dict(completed_symbol=symbol,events=len(rows),parents=len(parents))),flush=True)
        except (ValueError,KeyError,TypeError,OSError) as exc:
            errors.append(dict(symbol=symbol,reason=str(exc)));print(json.dumps(errors[-1]),flush=True)
    if {k:sha(v) for k,v in deps.items()}!=before:raise ValueError('dependency_drift')
    manifest=dict(results=results,errors=errors,all_symbols_completed=len(results)==len(SYMBOLS),
        dependency_sha256=before,baseline_manifest_sha256=sha(a.baseline/'manifest.json'),
        contract_sha256=sha(a.contract),implementation_sha256=sha(Path(__file__)),economic_validation=False,
        financial_writes=0,exchange_requests=0,threshold_search=False)
    with (a.output/'manifest.json').open('x') as f:json.dump(manifest,f,indent=2)
    if errors:raise SystemExit(1)
    summary=summarize(a.output)
    with (a.output/'summary.json').open('x') as f:json.dump(summary,f,indent=2)
    print(json.dumps(dict(summary=str(a.output/'summary.json'),total_events=summary['total_events'],
        overall=[g for g in summary['groups'] if g['scope']=='overall'])),flush=True)


if __name__=='__main__':main()
