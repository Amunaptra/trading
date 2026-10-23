"""Compare pooled idle and fresh Demo GETs; no exchange/config/process writes."""
from concurrent.futures import ThreadPoolExecutor
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import threading
import time
from unittest.mock import patch
from execution_layer_v4 import successor_demo_gateway_v2 as gateway_module
from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway, milliseconds
from execution_layer_v4.successor_demo_consumer_v2 import atomic


def main():
    root=Path('/srv/ai-server/trading')
    parser=argparse.ArgumentParser();parser.add_argument('--staged-proof',type=Path)
    args=parser.parse_args()
    settings=json.loads((root/'execution_layer_v4/config/settings.json').read_text())
    pooled=DemoGateway(settings)
    staged=None
    if args.staged_proof:
        if args.staged_proof.resolve().parent.parent!=(root/'backups').resolve():
            raise ValueError('exact_staged_idle_proof_required')
        seal=json.loads(args.staged_proof.read_text())
        transport='execution_layer_v4/src/successor_demo_transport_v2.py'
        test='execution_layer_v4/tests/test_successor_session_idle_v2.py'
        if (seal.get('passed') is not True or seal.get('tests')!=305 or seal.get('skips')!=0
                or seal.get('exchange_writes')!=0 or seal.get('canonical_code_changed') is not False
                or set(seal.get('hashes',{}))!={transport,test}):
            raise ValueError('exact305_idle_stage_required')
        stage=Path('/tmp/successor_session_idle_stage')
        for rel,expected in seal['hashes'].items():
            if hashlib.sha256((stage/Path(rel).name).read_bytes()).hexdigest()!=expected:
                raise ValueError('staged_idle_source_drift')
        for rel,expected in seal['baseline'].items():
            if hashlib.sha256((root/rel).read_bytes()).hexdigest()!=expected:
                raise ValueError('canonical_preimage_drift_before_comparison')
        spec=importlib.util.spec_from_file_location('execution_layer_v4.src._idle_comparison_stage',
            stage/Path(transport).name)
        module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
        with patch.object(gateway_module,'DemoTransport',module.DemoTransport):staged=DemoGateway(settings)
    path=root/'research_lab/reports'/('successor_idle_reads_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    proof=dict(status='WARMING',idle_seconds=90,exchange_writes=0,phases=[],
               raw_requests_or_account_payloads_logged=False,full_stability_proven=False)
    if staged:proof['staged_hashes']=seal['hashes'];proof['staged_proof']=str(args.staged_proof)

    def phase(gateway,label):
        barrier=threading.Barrier(3)
        def measure(name,call):
            def run():
                barrier.wait(timeout=5)
                prior=getattr(gateway.client._local,'session',None)
                started=time.monotonic();response=call()
                error=response.get('error');code=error.get('code') if isinstance(error,dict) else None
                if not isinstance(code,(str,int)) or len(str(code))>64:code=None
                return dict(endpoint=name,ok=response.get('ok') is True,
                    http_status=response.get('http_status'),error_code=code,
                    duration_ms=round((time.monotonic()-started)*1000),
                    attempts=response.get('read_attempt_count'),thread=threading.get_ident(),
                    previous_session=id(prior) if prior is not None else None,
                    resulting_session=id(getattr(gateway.client._local,'session',None)))
            return run
        calls=dict(account=gateway.client.account,orders=gateway.client.open_orders,
                   algos=gateway.client.open_algo_orders)
        results,_=gateway.parallel({k:measure(k,v) for k,v in calls.items()},
                                  deadline_ms=milliseconds()+7400)
        return dict(label=label,at_utc=datetime.now(timezone.utc).isoformat(),results=results,
                    metrics=gateway.client.read_metrics())
    try:
        proof['phases'].append(phase(pooled,'INITIAL_POOLED'))
        if staged:proof['phases'].append(phase(staged,'INITIAL_STAGED_IDLE_RETIREMENT'))
        proof['status']='WAITING_REAL_IDLE_INTERVAL'
        atomic(path,proof);print(json.dumps(dict(report=str(path),status=proof['status'])),flush=True)
        # The orchestration returns an active process handle during this wait.
        # Each individual sleep is bounded; no order authority is held.
        for _ in range(3):time.sleep(30)
        fresh=DemoGateway(settings)
        try:
            with ThreadPoolExecutor(max_workers=3) as pair:
                old=pair.submit(phase,pooled,'AFTER_IDLE_POOLED')
                new=pair.submit(phase,fresh,'AFTER_IDLE_FRESH_CONTROL')
                changed=pair.submit(phase,staged,'AFTER_IDLE_STAGED_RETIREMENT') if staged else None
                proof['phases'].extend([old.result(),new.result()])
                if changed:proof['phases'].append(changed.result())
        finally:fresh.pool.shutdown(wait=True)
        proof['status']='COMPARISON_COMPLETE'
        atomic(path,proof);print(json.dumps(dict(report=str(path),**proof)),flush=True)
    except Exception as exc:
        proof.update(status='DIAGNOSTIC_FAILED',error_type=type(exc).__name__)
        atomic(path,proof);raise
    finally:
        pooled.pool.shutdown(wait=True)
        if staged:staged.pool.shutdown(wait=True)


if __name__=='__main__':main()
