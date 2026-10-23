"""Staged canonical projection parity for the actual natural SAND closure."""
import hashlib
import importlib
import json
from pathlib import Path
import sys
import types
import unittest
from datetime import datetime,timezone


def main():
    root=Path('/srv/ai-server/trading');stage=Path('/tmp/successor_tp_stage')
    name='execution_layer_v4.sync_closed_trades_once';relative='execution_layer_v4/sync_closed_trades_once.py'
    original=hashlib.sha256((root/relative).read_bytes()).hexdigest()
    parent=importlib.import_module('execution_layer_v4')
    module=types.ModuleType(name);module.__file__=str(root/relative);module.__package__='execution_layer_v4'
    sys.modules[name]=module;parent.sync_closed_trades_once=module
    source=(stage/'sync_closed_trades_once.py').read_bytes()
    exec(compile(source,str(root/relative),'exec'),module.__dict__)
    test_name='execution_layer_v4.tests.test_successor_close_publish_priority'
    tests_parent=importlib.import_module('execution_layer_v4.tests')
    tests=types.ModuleType(test_name);tests.__file__=str(root/'execution_layer_v4/tests/test_successor_close_publish_priority.py');tests.__package__='execution_layer_v4.tests'
    sys.modules[test_name]=tests;tests_parent.test_successor_close_publish_priority=tests
    test_source=(stage/'test_successor_close_publish_priority.py').read_bytes()
    exec(compile(test_source,tests.__file__,'exec'),tests.__dict__)
    folder=root/'backups'/('successor_close_priority_staging_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));folder.mkdir()
    with (folder/'tests.txt').open('w') as output:
        result=unittest.TextTestRunner(stream=output,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames([
            test_name,'execution_layer_v4.tests.test_sync_closed_trades_cpc']))
    if not result.wasSuccessful() or result.skipped:raise ValueError('closed_projection_tests_failed')
    settings=json.loads((root/'execution_layer_v4/config/settings.json').read_text())
    existing=module.read_jsonl(root/'execution_layer_v4/runtime/closed_trades.jsonl',100000)
    expected=next(r for r in existing if r.get('plan_hash')=='37b9c91db2d2ebff22d17a77c99b08191b30ec23ec6ecfb2349977dc1894f920')
    known={r['plan_hash'] for r in existing if r.get('plan_hash')};known.remove(expected['plan_hash'])
    projected=module.build_closed_rows(settings,known_closed_plan_hashes=known,prioritize_new_successor_closes=True)
    actual=next(r for r in projected if r['plan_hash']==expected['plan_hash'])
    fields=('id','symbol','side','qty','entry_price','last_price','realized_pnl_usdt','commission_usdt','net_pnl_usdt','closed_at','outcome','outcome_source')
    checks={key:actual.get(key)==expected.get(key) for key in fields}
    proof=dict(passed=all(checks.values()),tests=result.testsRun,skips=0,checks=checks,
        hashes={relative:hashlib.sha256(source).hexdigest(),
            'execution_layer_v4/tests/test_successor_close_publish_priority.py':hashlib.sha256(test_source).hexdigest()},
        baseline_sha=original,actual_projected=actual,exchange_writes=0,canonical_history_changed=False)
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    atomic(folder/'proof.json',proof)
    print(json.dumps(dict(report=str(folder/'proof.json'),passed=proof['passed'],tests=result.testsRun,checks=checks)))
    if not proof['passed']:raise ValueError('actual_closed_projection_parity_failed')


if __name__=='__main__':main()
