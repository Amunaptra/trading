"""GET-only replay of an exact engineering batch; never publishes financial rows."""
import argparse
from contextlib import ExitStack
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import time
import hashlib
from unittest.mock import patch

from tools.probe_closed_parallel_reads import ReadOnlyCapture

ROOT = Path('/srv/ai-server/trading')


def main():
    from execution_layer_v4 import sync_closed_trades_once as sync
    from execution_layer_v4.src.binance_client import BinanceClient
    parser = argparse.ArgumentParser()
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--staging-proof',type=Path)
    args = parser.parse_args()
    if args.report.resolve().parent != ROOT/'research_lab/reports':
        raise ValueError('exact_engineering_report_required')
    proof = json.loads(args.report.read_text())
    if args.staging_proof:
        staged=json.loads(args.staging_proof.read_text())
        rel='execution_layer_v4/sync_closed_trades_once.py'
        source=Path('/tmp/closed_direct_exit_stage')/Path(rel).name
        sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
        if (staged.get('passed') is not True or staged.get('tests')!=81 or staged.get('skips')!=0
                or sha(ROOT/rel)!=staged.get('baseline',{}).get(rel)
                or sha(source)!=staged.get('hashes',{}).get(rel)):
            raise ValueError('exact_current_preimage_and_81_staged_tests_required')
        import types
        sync=types.ModuleType('closed_direct_exit_staged');sync.__file__=str(ROOT/rel)
        exec(compile(source.read_bytes(),str(ROOT/rel),'exec'),sync.__dict__)
    if (proof.get('test_kind') != 'SYNTHETIC_DEMO_ENGINEERING_ONLY'
            or proof.get('original_policy_restored_exact') is not True):
        raise ValueError('completed_restored_engineering_batch_required')
    plans = {p['candidate_id']: p['plan_hash'] for p in proof['plans']}
    hashes = {plans[a['candidate_id']] for a in proof['attempts'] if a['status']=='PROTECTED_OPEN'}
    if not 1 <= len(hashes) <= 10:
        raise ValueError('bounded_protected_cohort_required')
    settings = sync.read_json(ROOT/'execution_layer_v4/config/settings.json', {})
    if settings.get('base_url', '').rstrip('/') != 'https://demo-fapi.binance.com':
        raise ValueError('demo_only')
    runtime = ROOT/'execution_layer_v4/runtime'
    existing = sync.read_jsonl(runtime/'closed_trades.jsonl', 100000)
    expected = {r['plan_hash']: r for r in existing if r.get('plan_hash') in hashes}
    if set(expected) != hashes:
        raise ValueError('all_batch_closes_must_already_be_accounted')
    tail = sync.read_jsonl_tail(Path(settings.get('order_intents_path') or runtime/'order_intents.jsonl'),
                               int(settings.get('closed_sync_intent_limit', 300)))
    cpc = sync.load_cpc_runtime_intents(ROOT)
    intents = tail+cpc
    if not hashes <= {sync.plan_hash(r) for r in intents}:
        raise ValueError('cohort_outside_current_bounded_intent_tail')
    bounds = sync.actual_submit_bounds(intents, runtime)
    known = {sync.plan_hash(r) for r in intents}-hashes

    class DemoReadClient(BinanceClient):
        def _request(self, method, *args, **kwargs):
            if method != 'GET':
                raise ValueError('profile_forbids_exchange_writes')
            return super()._request(method, *args, **kwargs)

    capture = ReadOnlyCapture(DemoReadClient(settings))
    metrics = {}
    began = time.monotonic()
    with ExitStack() as stack:
        for name, value in [('read_jsonl_tail',tail), ('load_cpc_runtime_intents',cpc),
                            ('actual_submit_bounds',bounds), ('BinanceClient',capture)]:
            stack.enter_context(patch.object(sync,name,return_value=deepcopy(value) if name!='BinanceClient' else value))
        actual = sync.build_closed_rows(settings, known_closed_plan_hashes=known,
            prioritize_new_successor_closes=True, successor_only=True, read_metrics=metrics)
    fields = ('symbol','side','qty','entry_price','last_price','realized_pnl_usdt',
              'commission_usdt','net_pnl_usdt','closed_at','outcome','outcome_source')
    checks = {r['plan_hash']: all(r.get(f)==expected[r['plan_hash']].get(f) for f in fields)
              for r in actual if r.get('plan_hash') in expected}
    passed = set(checks)==hashes and all(checks.values()) and len(actual)==len(hashes)
    calls = []
    for key, value in capture.responses.items():
        path, params = json.loads(key)
        calls.append(dict(path=path,symbol=params['symbol'],seconds=value['seconds'],
                          attempts=value['attempts'],ok=value['response'].get('ok') is True))
    result = dict(source_report=str(args.report),staging_proof=str(args.staging_proof) if args.staging_proof else None,
        passed=passed,financial_parity=checks,
        elapsed_seconds=time.monotonic()-began,metrics=metrics,
        calls=sorted(calls,key=lambda r:r['seconds'],reverse=True),
        exchange_writes=0,canonical_history_written=False,runtime_policy_changed=False)
    path=ROOT/'research_lab/reports'/('successor_closed_batch_profile_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    sync.atomic_write(path,result)
    print(json.dumps(dict(report=str(path),**result)),flush=True)
    if not passed:
        raise SystemExit(1)


if __name__=='__main__':
    main()
