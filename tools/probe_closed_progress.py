"""Real DuckDB publication with canonical closed-row replay and a controlled read tail.

No exchange calls, live financial writes, settings changes or service restarts.
This proves publication ordering, not production latency or strategy returns.
"""
import argparse
from contextlib import ExitStack
from copy import deepcopy
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import tempfile
from threading import Event,get_ident
import time
import types
import sys
from unittest.mock import patch

ROOT=Path('/srv/ai-server/trading')


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    from execution_layer_v4 import sync_closed_trades_once as live
    parser=argparse.ArgumentParser();parser.add_argument('--report',type=Path,required=True)
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--staging-proof',type=Path);source.add_argument('--installed-backup',type=Path)
    source.add_argument('--session-stage-proof',type=Path)
    args=parser.parse_args();rel='execution_layer_v4/sync_closed_trades_once.py'
    if args.session_stage_proof:
        if args.session_stage_proof.resolve().parent.parent!=ROOT/'backups':
            raise ValueError('exact_session_staging_proof_required')
        proof=json.loads(args.session_stage_proof.read_text())
        stage=Path('/tmp/closed_session_stage');path=stage/Path(rel).name
        if proof.get('passed') is not True or proof.get('tests')!=93 or proof.get('skips')!=0:
            raise ValueError('exact_93_session_staging_required')
        for name,expected in proof['hashes'].items():
            if sha(stage/Path(name).name)!=expected:raise ValueError('session_staged_source_drift')
        for name,expected in proof['baseline'].items():
            if sha(ROOT/name)!=expected:raise ValueError('session_current_preimage_drift')
        name='execution_layer_v4.materialize_closed_trades_duckdb'
        parent=__import__('execution_layer_v4')
        staged_materializer=types.ModuleType(name);staged_materializer.__package__='execution_layer_v4'
        staged_materializer.__file__=str(ROOT/'execution_layer_v4/materialize_closed_trades_duckdb.py')
        exec(compile((stage/'materialize_closed_trades_duckdb.py').read_bytes(),staged_materializer.__file__,'exec'),staged_materializer.__dict__)
        sys.modules[name]=staged_materializer;parent.materialize_closed_trades_duckdb=staged_materializer
        sync=types.ModuleType('closed_session_staged');sync.__file__=str(ROOT/rel)
        exec(compile(path.read_bytes(),str(ROOT/rel),'exec'),sync.__dict__)
    elif args.staging_proof:
        proof=json.loads(args.staging_proof.read_text());path=Path('/tmp/closed_progress_stage')/Path(rel).name
        if (proof.get('passed') is not True or proof.get('tests')!=89 or proof.get('skips')!=0
                or proof.get('hashes',{}).get(rel)!=sha(path)
                or proof.get('baseline',{}).get(rel)!=sha(ROOT/rel)):
            raise ValueError('exact_89_staging_and_current_preimage_required')
        sync=types.ModuleType('closed_progress_staged');sync.__file__=str(ROOT/rel)
        exec(compile(path.read_bytes(),str(ROOT/rel),'exec'),sync.__dict__)
    else:
        if args.installed_backup.resolve().parent!=ROOT/'backups':raise ValueError('exact_backup_required')
        proof=json.loads((args.installed_backup/'proof.json').read_text())
        if (proof.get('passed') is not True or proof.get('tests')!=89 or proof.get('skips')!=0
                or proof.get('installed_hashes',{}).get(rel)!=sha(ROOT/rel)):
            raise ValueError('exact_89_installed_source_required')
        sync=live
    if args.report.resolve().parent!=ROOT/'research_lab/reports':raise ValueError('exact_engineering_report_required')
    cohort=json.loads(args.report.read_text())
    if cohort.get('test_kind')!='SYNTHETIC_DEMO_ENGINEERING_ONLY' or cohort.get('original_policy_restored_exact') is not True:
        raise ValueError('completed_engineering_batch_required')
    plans={p['candidate_id']:p['plan_hash'] for p in cohort['plans']}
    hashes={plans[a['candidate_id']] for a in cohort['attempts'] if a['status']=='PROTECTED_OPEN'}
    if not 2<=len(hashes)<=10:raise ValueError('bounded_multi_close_batch_required')
    runtime=ROOT/'execution_layer_v4/runtime';ledger=runtime/'closed_trades.jsonl'
    if ledger.stat().st_size>16777216:raise ValueError('bounded_ledger_snapshot_required')
    snapshot=ledger.read_bytes();existing=live.read_jsonl(ledger,100000)
    expected={r['plan_hash']:r for r in existing if r.get('plan_hash') in hashes}
    if set(expected)!=hashes:raise ValueError('canonical_financial_rows_required')
    settings=live.read_json(ROOT/'execution_layer_v4/config/settings.json',{})
    intents=live.read_jsonl_tail(Path(settings.get('order_intents_path') or runtime/'order_intents.jsonl'),
                               int(settings.get('closed_sync_intent_limit',300)))
    intents=[r for r in intents if live.plan_hash(r) in hashes]
    if {live.plan_hash(r) for r in intents}!=hashes:raise ValueError('exact_current_cohort_intents_required')
    slow_symbol=intents[0]['symbol'];release=Event();slow_finished=Event();caller=get_ident();publications=[]
    began=time.monotonic();metrics={}
    fields=('symbol','side','qty','entry_price','last_price','realized_pnl_usdt','commission_usdt',
            'net_pnl_usdt','closed_at','outcome','outcome_source')
    def replay(settings,records,bounds,indices,*unused):
        if records[indices[0]]['symbol']==slow_symbol:
            if not release.wait(25):raise TimeoutError('fast_db_publication_not_observed')
            slow_finished.set()
        return [deepcopy(expected[live.plan_hash(records[i])]) for i in indices]
    with tempfile.TemporaryDirectory(prefix='closed_progress_probe_',dir='/tmp') as folder:
        isolated=Path(folder);dest=isolated/'execution_layer_v4/runtime';dest.mkdir(parents=True)
        baseline=[r for r in existing if r.get('plan_hash') not in hashes]
        live.write_jsonl(dest/'closed_trades.jsonl',baseline)
        prepare=sync.prepare_close_publication
        def publish(rows):
            if get_ident()!=caller:raise ValueError('worker_attempted_publication')
            publisher.publish(rows)
            model=json.loads((isolated/'research_lab/reports/v4_closed_trades_db_read_model.json').read_text())
            publications.append(dict(after_seconds=time.monotonic()-began,
                slow_finished=slow_finished.is_set(),parity=model['parity']['ok'],
                cohort_rows=sum(r.get('plan_hash') in hashes for r in model['closed_trades'])))
            release.set()
        with ExitStack() as stack:
            publisher=sync.CloseProgressPublisher(isolated,dest,baseline,
                **({'exit_stack':stack} if args.session_stage_proof else {}))
            for name,value in [('read_jsonl_tail',intents),('load_cpc_runtime_intents',[]),
                               ('actual_submit_bounds',{}),('BinanceClient',None)]:
                stack.enter_context(patch.object(sync,name,return_value=value))
            stack.enter_context(patch.object(sync,'_project_closed_intents',side_effect=replay))
            stack.enter_context(patch.object(sync,'prepare_close_publication',
                side_effect=lambda root,old,fresh:prepare(ROOT,old,fresh)))
            rows=sync.build_closed_rows(dict(settings,runtime_dir=str(dest)),known_closed_plan_hashes=set(),
                prioritize_new_successor_closes=True,successor_only=True,read_metrics=metrics,on_verified_rows=publish)
            final=publisher.finalize(baseline,rows)
            if args.session_stage_proof:
                live.write_jsonl(dest/'closed_trades.jsonl',final)
                final_db=publisher.materialize()
                if not all(final_db['parity'].values()):raise ValueError('final_session_db_parity_failed')
        actual={r['plan_hash']:r for r in final if r.get('plan_hash') in hashes}
        parity={key:all(actual.get(key,{}).get(f)==expected[key].get(f) for f in fields) for key in hashes}
        timing=all(all(actual[key].get(f)==value for f,value in publisher.timings[actual[key]['id']].items()) for key in hashes)
        early=bool(publications and publications[0]['slow_finished'] is False
                   and 0<publications[0]['cohort_rows']<len(hashes) and publications[0]['parity'])
        passed=early and all(parity.values()) and len(actual)==len(hashes) and timing and slow_finished.is_set()
        result=dict(passed=passed,source_sha256=sha(path if args.staging_proof or args.session_stage_proof else ROOT/rel),
            single_owned_materialization_session=bool(args.session_stage_proof),
            projection_provider='REPLAY_OF_CANONICAL_EXCHANGE_ATTRIBUTED_CLOSES',controlled_slow_symbol=slow_symbol,
            first_database_publication_before_slow_read_finished=early,financial_parity=parity,
            first_publication_times_preserved=timing,publications=publications,metrics=metrics,
            elapsed_seconds=time.monotonic()-began,exchange_calls=0,exchange_writes=0,
            live_financial_data_written=False,live_policy_changed=False,economic_validation=False,
            ledger_snapshot_sha256=hashlib.sha256(snapshot).hexdigest())
    report=ROOT/'research_lab/reports'/('closed_progress_probe_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    live.atomic_write(report,result);print(json.dumps(dict(report=str(report),**result)),flush=True)
    if not passed:raise SystemExit(1)


if __name__=='__main__':main()
