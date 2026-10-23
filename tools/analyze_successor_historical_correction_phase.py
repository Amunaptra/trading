"""Annual unchanged all-seed phase diagnostic; one symbol in RAM."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal as D
import importlib
import json
from pathlib import Path
from tools.analyze_successor_correction_phase import analyze_history
from tools.analyze_successor_historical_price_layer import archives, SYMBOLS, sha


def accumulate(groups, pairs, record):
    seed=record['seed'];side=seed['side']
    if side not in ('long','short'):raise ValueError('invalid_side')
    month=datetime.fromtimestamp(seed['confirmed_at']/1000,timezone.utc).strftime('%Y-%m')
    phases={(p['phase'],p['geometry']):p for p in record['phases']}
    if len(phases)!=len(record['phases']):raise ValueError('duplicate_phase')
    for scope,label in (('overall','ALL'),('symbol',record['symbol']),('month',month)):
        for direction in ('all',side):
            for terminal in ('all',record['terminal_status']):
                for phase in ('CONFIRMATION','CROSS'):
                    for geometry in ('COMMON_ORIGIN','PHASE_THREE_BAR'):
                        key=(scope,label,direction,terminal,phase,geometry)
                        g=groups.setdefault(key,dict(denominator=0,n=0,states=Counter(),resolved=0,gross=D(0),stress=D(0)))
                        g['denominator']+=1;p=phases.get((phase,geometry))
                        if p is None:continue
                        g['n']+=1;g['states'][p['state']]+=1
                        if p['ideal_gross_r'] is not None:
                            g['resolved']+=1;g['gross']+=D(p['ideal_gross_r']);g['stress']+=D(p['stress_10bp_r'])
            for geometry in ('COMMON_ORIGIN','PHASE_THREE_BAR'):
                a=phases.get(('CONFIRMATION',geometry));b=phases.get(('CROSS',geometry))
                key=(scope,label,direction,geometry)
                g=pairs.setdefault(key,Counter())
                if a and b and a['ideal_gross_r'] is not None and b['ideal_gross_r'] is not None:
                    g[a['state']+'->'+b['state']]+=1


def format_groups(groups,pairs):
    return dict(groups=[dict(scope=k[0],label=k[1],side=k[2],terminal_status=k[3],phase=k[4],geometry=k[5],
        seed_denominator=g['denominator'],phase_available=g['n'],states=dict(g['states']),resolved=g['resolved'],
        ideal_mean_r=str(g['gross']/g['resolved']) if g['resolved'] else None,
        stress_10bp_mean_r=str(g['stress']/g['resolved']) if g['resolved'] else None) for k,g in sorted(groups.items())],
        paired=[dict(scope=k[0],label=k[1],side=k[2],geometry=k[3],common_resolved=sum(g.values()),
                     transitions=dict(g)) for k,g in sorted(pairs.items())])


def summarize(directory):
    manifest=json.loads((directory/'manifest.json').read_bytes())
    if manifest['errors'] or [p['symbol'] for p in manifest['results']]!=list(SYMBOLS):raise ValueError('incomplete_run')
    groups={};pairs={};seen=set();terminal=Counter();proof=[]
    for item in manifest['results']:
        path=directory/(item['symbol']+'.json')
        if path.stat().st_size>192*1024**2 or sha(path)!=item['sha256']:raise ValueError('result_hash_or_bound')
        data=json.loads(path.read_bytes())
        if data['symbol']!=item['symbol'] or len(data['rows'])!=item['seeds']:raise ValueError('result_owner_or_count')
        for row in data['rows']:
            identity=row['seed']['identity']
            if row['symbol']!=item['symbol'] or identity in seen:raise ValueError('foreign_or_duplicate_seed')
            seen.add(identity);terminal[row['terminal_status']]+=1;accumulate(groups,pairs,row)
        proof.append(dict(symbol=item['symbol'],result_sha256=item['sha256'],archives=data['archive_proof'],input_bars=data['input_bars']))
    return dict(seeds=len(seen),terminal_states=dict(terminal),**format_groups(groups,pairs),proof=proof,
        manifest_sha256=sha(directory/'manifest.json'),source_manifest=manifest,
        economic_validation=False,threshold_search=False,financial_writes=0,exchange_requests=0,
        runtime_authority='NONE',execution_authority='NONE',scope='HISTORICAL_ALL_SEED_PRICE_TOUCH_ASSUMED_VISIBILITY_NOT_NET_PNL')


def main():
    p=argparse.ArgumentParser()
    for name in ('root','contract','output'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();a.output.mkdir(exist_ok=False)
    names=['research_lab.cpc_successor_v1.correction_phase_v3','research_lab.cpc_successor_v1.impulse_origin_v3',
           'research_lab.cpc_successor_v1.formation_motif_v3','research_lab.cpc_successor_v1.setup_lifecycle_v3',
           'tools.analyze_successor_correction_phase','tools.analyze_successor_motif_payoff',
           'tools.analyze_successor_historical_price_layer']
    deps={n:Path(importlib.import_module(n).__file__) for n in names};before={n:sha(p) for n,p in deps.items()}
    results=[];errors=[]
    for symbol in SYMBOLS:
        try:
            bars,proof=archives(a.root,symbol,'5m')
            for b in bars:b.update(received_at_ms=b['close_time']+1,receipt_origin='HISTORICAL_CLOSE_PLUS_1MS_ASSUMED_NOT_RECEIPT')
            rows=analyze_history(symbol,bars)
            if any(sha(Path(ref['path']))!=ref['sha256'] for ref in proof):raise ValueError('archive_changed')
            path=a.output/(symbol+'.json')
            with path.open('x') as f:json.dump(dict(symbol=symbol,rows=rows,archive_proof=proof,input_bars=len(bars)),f,separators=(',',':'))
            results.append(dict(symbol=symbol,seeds=len(rows),sha256=sha(path)))
            print(json.dumps(dict(completed_symbol=symbol,seeds=len(rows),input_bars=len(bars))),flush=True)
            del bars,rows
        except (ValueError,KeyError,TypeError,OSError) as exc:
            errors.append(dict(symbol=symbol,reason=str(exc)));print(json.dumps(errors[-1]),flush=True)
    if {n:sha(p) for n,p in deps.items()}!=before:raise ValueError('dependency_drift')
    manifest=dict(results=results,errors=errors,contract_sha256=sha(a.contract),implementation_sha256=sha(Path(__file__)),
                  dependency_sha256=before,economic_validation=False,exchange_requests=0,financial_writes=0)
    with (a.output/'manifest.json').open('x') as f:json.dump(manifest,f,indent=2)
    if errors:raise SystemExit(1)
    summary=summarize(a.output)
    with (a.output/'summary.json').open('x') as f:json.dump(summary,f,indent=2)
    print(json.dumps(dict(seeds=summary['seeds'],terminal_states=summary['terminal_states'],
        overall=[g for g in summary['groups'] if g['scope']=='overall' and g['terminal_status']=='all'])),flush=True)


if __name__=='__main__':main()
