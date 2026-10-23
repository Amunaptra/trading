"""Read-only real eight-close replay: capture once, compare tested preimage."""
import argparse
from collections import Counter
from contextlib import ExitStack
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from threading import Lock
import time
import types
from unittest.mock import patch

ROOT = Path('/srv/ai-server/trading')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ReadOnlyCapture:
    def __init__(self, client):
        self.client = client
        self.responses = {}
        self.calls = []
        self.lock = Lock()
        self.replay_only = False

    def signed_get(self, path, params):
        if path not in ('/fapi/v1/userTrades', '/fapi/v1/allAlgoOrders', '/fapi/v1/order'):
            raise ValueError('unexpected_read_path')
        key = json.dumps([path, params], sort_keys=True)
        with self.lock:
            if self.replay_only:
                self.calls.append(key)
                return deepcopy(self.responses[key]['response'])
            if key in self.responses and self.responses[key]['response'].get('ok'):
                raise ValueError('unexpected_duplicate_network_read')
        started = time.monotonic()
        result = self.client.signed_get(path, params)
        with self.lock:
            self.calls.append(key)
            previous = self.responses.get(key, {})
            self.responses[key] = dict(response=deepcopy(result), seconds=time.monotonic()-started,
                attempts=previous.get('attempts', 0)+1)
        return result

    def user_trades(self, symbol, limit):
        return self.signed_get('/fapi/v1/userTrades', dict(symbol=symbol, limit=limit))

    def all_algo_orders(self, symbol, limit):
        return self.signed_get('/fapi/v1/allAlgoOrders', dict(symbol=symbol, limit=limit))


def main():
    from execution_layer_v4 import sync_closed_trades_once as old
    from execution_layer_v4.src.binance_client import BinanceClient
    parser = argparse.ArgumentParser()
    parser.add_argument('--staging-proof', type=Path, required=True)
    args = parser.parse_args()
    proof = json.loads(args.staging_proof.read_text())
    rel = 'execution_layer_v4/sync_closed_trades_once.py'
    staged = Path('/tmp/closed_parallel_reads_stage/sync_closed_trades_once.py')
    if (proof.get('passed') is not True or proof.get('tests') != 59 or proof.get('skips') != 0
            or sha(ROOT/rel) != proof['baseline'][rel] or sha(staged) != proof['hashes'][rel]):
        raise ValueError('tested_stage_and_current_preimage_required')
    new = types.ModuleType('staged_closed_projection'); new.__file__ = str(ROOT/rel)
    exec(compile(staged.read_bytes(), str(ROOT/rel), 'exec'), new.__dict__)
    settings = json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text())
    if settings.get('base_url', '').rstrip('/') != 'https://demo-fapi.binance.com':
        raise ValueError('demo_only')
    runtime = ROOT/'execution_layer_v4/runtime'
    existing = old.read_jsonl(runtime/'closed_trades.jsonl', 100000)
    cohort = json.loads((ROOT/'research_lab/reports/successor_parallel_demo_20261007T173344Z.json').read_text())
    hashes = {p['plan_hash'] for p in cohort['plans']}
    expected = {r['plan_hash']: r for r in existing if r.get('plan_hash') in hashes}
    if len(expected) != 8:
        raise ValueError('exact_eight_actual_financial_rows_required')
    tail = old.read_jsonl_tail(Path(settings.get('order_intents_path') or runtime/'order_intents.jsonl'),
                              int(settings.get('closed_sync_intent_limit', 300)))
    cpc = old.load_cpc_runtime_intents(ROOT)
    all_intents = tail + cpc
    bounds = old.actual_submit_bounds(all_intents, runtime)
    known = {old.plan_hash(row) for row in all_intents} - set(expected)

    class DemoReadClient(BinanceClient):
        def _request(self, method, *args, **kwargs):
            if method != 'GET':
                raise ValueError('read_only_probe_no_exchange_writes')
            return super()._request(method, *args, **kwargs)

    capture = ReadOnlyCapture(DemoReadClient(settings))
    def run(module, metrics=None):
        with ExitStack() as stack:
            stack.enter_context(patch.object(module, 'read_jsonl_tail', return_value=deepcopy(tail)))
            stack.enter_context(patch.object(module, 'load_cpc_runtime_intents', return_value=deepcopy(cpc)))
            stack.enter_context(patch.object(module, 'actual_submit_bounds', return_value=bounds))
            stack.enter_context(patch.object(module, 'BinanceClient', return_value=capture))
            stack.enter_context(patch.object(module, 'utc_now', return_value='PARITY_ONLY'))
            kwargs = dict(known_closed_plan_hashes=known, prioritize_new_successor_closes=True, successor_only=True)
            if metrics is not None:
                kwargs['read_metrics'] = metrics
            return module.build_closed_rows(settings, **kwargs)
    metrics = {}
    actual = run(new, metrics)
    actual_calls = list(capture.calls)
    capture.calls.clear(); capture.replay_only = True
    replay = run(new, {})
    logical_calls = list(capture.calls)
    capture.calls.clear()
    reference = run(old)
    fields = ('id', 'symbol', 'side', 'qty', 'entry_price', 'last_price', 'realized_pnl_usdt',
              'commission_usdt', 'net_pnl_usdt', 'closed_at', 'outcome', 'outcome_source')
    checks = {r['plan_hash']: {f: r.get(f) == expected[r['plan_hash']].get(f) for f in fields}
              for r in actual if r.get('plan_hash') in expected}
    passed = (len(actual) == len(reference) == len(checks) == 8 and actual == reference == replay
        and all(all(c.values()) for c in checks.values())
        and Counter(logical_calls) == Counter(capture.calls) and metrics.get('quality') == 'OK')
    report = dict(passed=passed, real_closed_rows=len(actual), same_full_rows_as_preimage=actual == reference,
        same_logical_get_multiset=Counter(logical_calls) == Counter(capture.calls), metrics=metrics,
        extra_transport_retry_gets=len(actual_calls)-len(logical_calls),
        financial_checks=checks, preimage_sha=proof['baseline'][rel], source_sha=sha(staged),
        actual_network_gets=len(actual_calls), sum_individual_get_seconds=sum(r['seconds'] for r in capture.responses.values()),
        exchange_writes=0, canonical_history_written=False, orders_opened=0)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    folder = ROOT/'backups'/f'closed_parallel_actual_{stamp}'; folder.mkdir()
    (folder/'captured-responses.json').write_text(json.dumps(capture.responses))
    (folder/'intents.json').write_text(json.dumps(all_intents))
    (folder/'projected-rows.json').write_text(json.dumps(actual))
    (folder/'proof.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(dict(report=str(folder/'proof.json'), **report)), flush=True)
    if not passed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
