"""One bounded preparation probe; authenticated GETs only, no publication/action."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import threading
import time
import types
from tools.deploy_closed_hot_first import ROOT


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--staged', action='store_true')
    parser.add_argument('--closed-symbol', help='Inject only an isolated stale-position row; never publish/apply it')
    parser.add_argument('--closed-side', choices=('long', 'short'), default='long')
    args = parser.parse_args()
    canonical = ROOT/'execution_layer_v4/profit_lock_mirror_once.py'
    source = Path('/tmp/management_snapshot_stage/profit_lock_mirror_once.py') if args.staged else canonical
    module = types.ModuleType('management_snapshot_probe'); module.__file__ = str(canonical)
    exec(compile(source.read_bytes(), str(canonical), 'exec'), module.__dict__)
    settings = module.read_json(ROOT/'execution_layer_v4/config/settings.json', {})
    calls = {'position_risk': 0, 'algo_history': 0}; guard = threading.Lock()
    original = module.BinanceClient
    class ReadOnlyClient(original):
        def position_risk(self, symbol=None):
            with guard: calls['position_risk'] += 1
            return super().position_risk(symbol)
        def all_algo_orders(self, symbol, limit):
            with guard: calls['algo_history'] += 1
            return super().all_algo_orders(symbol, limit)
        def signed_post(self, *args, **kwargs): raise AssertionError('probe_has_no_write_authority')
        def signed_delete(self, *args, **kwargs): raise AssertionError('probe_has_no_write_authority')
    module.BinanceClient = ReadOnlyClient
    rows = []
    for path in module.configured_state_paths(settings):
        if path.name == 'state.json': continue
        if path.stat().st_size > 16777216: raise ValueError('input_snapshot_exceeds_bound')
        rows.extend(module.extract_rows(module.read_json(path, None)))
    if args.closed_symbol:
        symbol = args.closed_symbol.upper()
        if not symbol.isalnum() or not symbol.endswith('USDT'): raise ValueError('invalid_probe_symbol')
        rows.append({'symbol': symbol, 'position': {'positionAmt': '1' if args.closed_side == 'long' else '-1'},
                     'plan_snapshot': {'symbol': symbol}})
    started = time.monotonic()
    prepared, actionable, errors = module.prepare_management_rows(settings, rows, module.load_symbol_rules(settings))
    report = dict(at_utc=datetime.now(timezone.utc).isoformat(), staged=args.staged,
        source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(), input_count=len(rows),
        prepared_symbols=[row['symbol'] for row in prepared], actionable_count=len(actionable),
        errors=errors, calls=calls, elapsed_seconds=round(time.monotonic()-started, 4),
        exchange_writes=0, lifecycle_publication=False)
    if args.closed_symbol:
        report.update(closed_sibling_probe=args.closed_symbol.upper(),
            closed_sibling_ignored=not errors and args.closed_symbol.upper() not in report['prepared_symbols'],
            synthetic_row_published=False)
    path = ROOT/'research_lab/reports'/('management_snapshot_probe_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    path.write_text(json.dumps(report, indent=2))
    print(json.dumps(dict(report=str(path), **report)), flush=True)


if __name__ == '__main__': main()
