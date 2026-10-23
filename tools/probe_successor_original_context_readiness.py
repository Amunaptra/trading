"""Re-evaluate a bounded deterministic sample at original decision cutoffs.

Child uses the production feed image's existing read-only context reader. No
context cache insertion, exchange request, repair, model or Collector change.
"""
import argparse
from collections import Counter
from datetime import datetime,timezone
import base64,gzip,hashlib,io,json
from pathlib import Path
import subprocess
import sys
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.capture_successor_short_cluster_sources import record

CHILD='''import hashlib,json,os,sys,time
os.nice(15)
from pathlib import Path
from research_lab.cpc_successor_v1.entry_context_v2 import capture_closed_context
from research_lab.cpc_successor_v1.entry_window_v2 import build_entry_window
root=Path('/srv/ai-server/trading');rows=[]
policy_raw=(root/'research_lab/config/cpc_successor_entry_window_v2.json').read_bytes()
if hashlib.sha256(policy_raw).hexdigest()!='5567657975b32079730088fe1fa197fbf97dc74dbddfcf65c546d59c75a8362c':raise ValueError('unchanged_entry_policy_pin')
policy=json.loads(policy_raw)
for index,r in enumerate(json.load(sys.stdin),1):
    start=time.monotonic()
    bars=r.pop('closed_5m_bars',None)
    try:
        structures,barriers=capture_closed_context(root,r['symbol'],r['decision_time'],r['evaluated_at_ms'])
        r.update(context_rebuilt=True,statuses={s:v['status'] for s,v in structures.items()},
            bridges={s:v['source_bridge'] for s,v in structures.items()})
        if bars is not None:
            r['counterfactual_patterns']={side:build_entry_window(structure=structures[side],
                closed_5m_bars=bars,barriers=barriers[side],policy=policy,as_of_ms=r['evaluated_at_ms'])
                for side in ('long','short')}
            if 'expected_native' in r:
                original=r['expected_native'];side=r['side'];actual=r['counterfactual_patterns'][side]
                fields=('status','reason_codes','route','signal_close_time','first_breakout_close_time',
                    'signal_reference','stop_price','target_price','frozen_breakout_level',
                    'entry_extension_r','remaining_target_space_r','barrier_price','barrier_evidence')
                r['native_differences']={k:dict(original=original.get(k),rebuilt=actual.get(k))
                    for k in fields if original.get(k)!=actual.get(k)}
                r['regime_context_equal']=structures[side]['regime']==original.get('regime_context')
    except (ValueError,OSError) as exc:r.update(context_rebuilt=False,error=str(exc))
    r['elapsed_seconds']=time.monotonic()-start;rows.append(r)
    if index%40==0:print(json.dumps(dict(readonly_contexts_done=index)),file=sys.stderr,flush=True)
hashes={p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in (
    'research_lab/cpc_successor_v1/entry_context_v2.py',
    'research_lab/cpc_successor_v1/causal_structure.py',
    'research_lab/alpha_program_v1/cpc_feature_snapshot.py',
    'research_lab/cpc_successor_v1/entry_window_v2.py')}
print(json.dumps(dict(rows=rows,context_implementation_hashes=hashes,exchange_requests=0,runtime_writes=0)))
'''


def executed_cases(source):
    if (source['expected']!=63 or source['matched']!=63 or source['missing']
            or len(source['rows'])!=63 or len({r['candidate'] for r in source['rows']})!=63):
        raise ValueError('complete_frozen_executed_63_required')
    cases=[]
    for r in source['rows']:
        e=r['original_pattern_event'];native=r['original_native_result'];archive=e['aggressor_flow_evidence']
        with gzip.GzipFile(fileobj=io.BytesIO(base64.b64decode(archive['gzip_base64'],validate=True))) as stream:
            raw=stream.read(262145)
        if len(raw)>262144 or len(raw)!=archive['raw_bytes'] or hashlib.sha256(raw).hexdigest()!=archive['raw_sha256']:
            raise ValueError('original_executed_archive_identity')
        if hashlib.sha256(json.dumps(e,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()!=r['record_sha256']:
            raise ValueError('original_executed_event_hash')
        body=json.loads(raw);bars=body['work']['source']['bars']
        if (e['results'][r['cash']['side']]!=native or e['symbol']!=r['cash']['symbol']
                or body['work']['source']['source_evidence_id']!=r['signal']['source_evidence_id']
                or len(bars)!=24 or bars[-1]['close_time']!=r['signal']['close_time']):
            raise ValueError('original_executed_source_identity')
        cases.append(dict(candidate=r['candidate'],symbol=e['symbol'],side=r['cash']['side'],outcome=r['cash']['outcome'],
            net=r['cash']['net_pnl_usdt'],decision_time=native['decision_time'],close_time=e['close_time'],
            evaluated_at_ms=e['evaluated_at_ms'],recorded_at_ms=e['recorded_at_ms'],
            expected_native=native,closed_5m_bars=bars,pointer=r['pointer']))
    return cases


def executed_followup(output):
    source=STAGE/'successor_cost_followup_sources_20261016_v2.json';raw=source.read_bytes()
    if hashlib.sha256(raw).hexdigest()!='c23e01fb8760366ef0d655c2b99fd24271c80c75eeb95d1b6a91e13d656781db':
        raise ValueError('frozen_executed_source_pin')
    cases=executed_cases(json.loads(raw))
    print(json.dumps(dict(readonly_executed_contexts_started=len(cases))),flush=True)
    result=subprocess.run(['sudo','docker','exec','-i','ix-trading-entry-v2-feed-1','python','-c',CHILD],
        input=json.dumps(cases),text=True,capture_output=True,timeout=240)
    if result.returncode:raise RuntimeError('readonly_executed_child_failed:'+result.stderr[-2000:])
    out=json.loads(result.stdout)
    if len(out['rows'])!=63 or {r['candidate'] for r in out['rows']}!={r['candidate'] for r in cases}:raise ValueError('complete_executed_child_result')
    out.update(captured_at=datetime.now(timezone.utc).isoformat(),source_sha256=hashlib.sha256(raw).hexdigest(),
        role='CURRENT_READONLY_CANONICAL_CACHE_RECONSTRUCTION_AT_ORIGINAL_EVALUATION_NOT_ORIGINAL_PREPARATION_CACHE_SNAPSHOT',
        original_full_context_archive_recovered=False,financial_writes=0,runtime_writes=0,
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with output.open('x',encoding='utf-8') as stream:json.dump(out,stream,sort_keys=True,indent=2)
    print(json.dumps(dict(count=63,rebuilt=sum(r['context_rebuilt'] for r in out['rows']),
        regime_matches=sum(r.get('regime_context_equal',False) for r in out['rows']),
        native_exact=sum(r['context_rebuilt'] and not r.get('native_differences') for r in out['rows']),
        errors=dict(Counter(r.get('error') for r in out['rows'] if not r['context_rebuilt'])),
        differences=[dict(symbol=r['symbol'],fields=list(r.get('native_differences',{}))) for r in out['rows'] if r.get('native_differences')],
        elapsed_seconds=sum(r['elapsed_seconds'] for r in out['rows']))))


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
    p.add_argument('--all-waits',action='store_true');p.add_argument('--executed-followup',action='store_true');a=p.parse_args()
    if a.output.exists() or a.output.resolve().parent!=STAGE:raise ValueError('new_stage_output')
    if a.executed_followup:
        if a.all_waits:raise ValueError('single_population_required')
        return executed_followup(a.output)
    source=STAGE/'successor_context_arrival_20261015_v1.json';raw=source.read_bytes();arrival=json.loads(raw)
    # First/last three names at each of the two largest incomplete cohorts.
    # Selection uses missing-context clocks/names, never later trading outcomes.
    groups={}
    for r in arrival['rows']:
        if r['wait_context']:groups.setdefault(r['close_time'],[]).append(r)
    clocks=sorted(groups,key=lambda t:(-len(groups[t]),t))[:2]
    selected=[]
    for t in clocks:
        group=sorted(groups[t],key=lambda r:r['symbol'])
        selected.extend({r['symbol']:r for r in group[:3]+group[-3:]}.values())
    if a.all_waits:
        selected=[r for r in arrival['rows'] if r['wait_context']]
        if len(selected)!=416:raise ValueError('whole_416_wait_scope')
    elif len(selected)!=12:raise ValueError('deterministic_twelve_case_scope')
    index=STAGE/'successor_first_reload_hour_index_20261015_v1.sqlite3'
    import sqlite3
    cases=[];pointer_bytes=0
    with sqlite3.connect(index.as_uri()+'?mode=ro',uri=True) as db:
        db.execute('PRAGMA query_only=ON')
        for r in selected:
            pointer=json.loads(db.execute('SELECT pointer FROM patterns WHERE symbol=? AND close_time=?',
                (r['symbol'],r['close_time'])).fetchone()[0])
            path=Path(pointer['path']).resolve()
            if not path.is_relative_to(ROOT/'data_lake/cpc_successor/entry_v2_coverage') or not 0<pointer['bytes']<=1000000:
                raise ValueError('exact_pointer_scope')
            with path.open('rb') as f:f.seek(pointer['offset']);line=f.read(pointer['bytes'])
            event,claimed=record(line);pointer_bytes+=len(line)
            if (claimed!=pointer['record_sha256'] or event['symbol']!=r['symbol'] or event['close_time']!=r['close_time']
                    or not any(event['results'].get(s,{}).get('status')=='WAIT_CONTEXT' for s in ('long','short'))):
                raise ValueError('original_wait_identity')
            at=event['evaluated_at_ms']
            if not r['close_time']<at<=event['recorded_at_ms']:raise ValueError('original_evaluation_clock')
            case=dict(symbol=r['symbol'],close_time=r['close_time'],decision_time=r['decision_time'],
                evaluated_at_ms=at,recorded_at_ms=event['recorded_at_ms'],pointer=pointer,
                earliest_raw_received_at_ms=r['earliest_raw_received_at_ms'])
            if a.all_waits:
                archive=event['aggressor_flow_evidence']
                with gzip.GzipFile(fileobj=io.BytesIO(base64.b64decode(archive['gzip_base64'],validate=True))) as stream:
                    content=stream.read(262145)
                if (len(content)>262144 or len(content)!=archive['raw_bytes']
                        or hashlib.sha256(content).hexdigest()!=archive['raw_sha256']):raise ValueError('original_archive_hash')
                body=json.loads(content);receipts=body['work']['receipts'];bars=body['work']['source']['bars']
                if (body['work']['symbol']!=r['symbol'] or len(receipts)!=24 or len(bars)!=24
                        or bars[-1]['close_time']!=r['close_time'] or any(b['received_at_ms']>at for b in receipts)):
                    raise ValueError('original_closed_prefix_asof')
                if any(x['close_time']!=y['close_time'] or any(str(x[k])!=str(y[k]) for k in ('open','high','low','close'))
                        for x,y in zip(receipts,bars)):
                    # Decimal equality allows normalized JSON numeric/string representations.
                    from decimal import Decimal as D
                    if any(x['close_time']!=y['close_time'] or any(D(str(x[k]))!=D(str(y[k])) for k in ('open','high','low','close'))
                            for x,y in zip(receipts,bars)):raise ValueError('original_price_projection')
                case['closed_5m_bars']=bars
            cases.append(case)
    command=['sudo','docker','exec','-i','ix-trading-entry-v2-feed-1','python','-c',CHILD]
    print(json.dumps(dict(readonly_cases_started=len(cases),original_pointer_bytes=pointer_bytes)),flush=True)
    result=subprocess.run(command,input=json.dumps(cases),text=True,capture_output=True,timeout=600 if a.all_waits else 180)
    if result.returncode:raise RuntimeError('readonly_child_failed:'+result.stderr[-2000:])
    out=json.loads(result.stdout)
    if len(out['rows'])!=len(cases):raise ValueError('complete_child_result')
    out.update(captured_at=datetime.now(timezone.utc).isoformat(),arrival_sha256=hashlib.sha256(raw).hexdigest(),
        pointer_bytes_read=pointer_bytes,selection=('ALL_FROZEN_416_WAIT_CONTEXT_EVENTS' if a.all_waits else 'FIRST_LAST_THREE_NAMES_AT_TWO_LARGEST_WAIT_CONTEXT_CLOCKS'),
        original_context_archive_available=False,
        role='CURRENT_READER_RECONSTRUCTION_FROM_CURRENT_CACHE_WITH_ORIGINAL_RECEIPT_CUTOFF_NOT_ORIGINAL_CACHE_PROOF',
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with a.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    patterns=[p for r in out['rows'] for p in r.get('counterfactual_patterns',{}).values()]
    print(json.dumps(dict(cases=len(out['rows']),rebuilt=sum(r['context_rebuilt'] for r in out['rows']),
        counterfactual_statuses=dict(Counter(p['status'] for p in patterns)),
        errors=dict(Counter(r.get('error') for r in out['rows'] if not r['context_rebuilt'])),
        elapsed_seconds=sum(r['elapsed_seconds'] for r in out['rows']),pointer_bytes_read=pointer_bytes)))


if __name__=='__main__':main()
