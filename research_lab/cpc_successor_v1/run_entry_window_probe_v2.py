"""Explicit one-symbol OHLC prototype replay. Never runs in a service loop."""
import argparse
import json
from pathlib import Path
import time
import urllib.parse
import urllib.request

from research_lab.alpha_program_v1.shared_public_store import SharedPublicStore
from research_lab.alpha_program_v1.cpc_feature_snapshot import _bars
from .run_structure_sweep import _scan_symbol, _atomic_json
from .entry_window_v2 import build_entry_window, confirmed_barriers, FIVE_MINUTES


def run(root, symbol, side, decision, five_minute_bars):
    context_asof = decision+120000
    structure = next(r for r in _scan_symbol((str(root), symbol, decision, context_asof, 1600))
                     if r['side'] == side)
    with SharedPublicStore(root, readonly=True) as store:
        raw = [json.loads(row[0]) for row in store.db.execute(
            "SELECT payload FROM observations WHERE kind='klines' AND symbol=? AND event<=? "
            "AND event>=? AND json_extract(payload,'$.received_at_ms')<=? ORDER BY event,ref",
            (symbol, decision, decision-1599*3600000, context_asof))]
    canonical, conflicts = _bars(raw, symbol, decision, context_asof)
    if conflicts:
        raise ValueError('conflicting_context_receipts')
    policy = json.loads((root/'research_lab/config/cpc_successor_entry_window_v2.json').read_text())
    barriers = confirmed_barriers(canonical, decision, side)
    timeline = []
    for stamp in [decision]+sorted({int(r['close_time']) for r in five_minute_bars
                                   if decision < int(r['close_time']) <= decision+12*FIVE_MINUTES}):
        result = build_entry_window(structure=structure, closed_5m_bars=five_minute_bars,
                                   barriers=barriers, policy=policy, as_of_ms=stamp)
        timeline.append(result)
    return {'schema_version': 'CPCSuccessorEntryWindowProbeV2', 'symbol': symbol, 'side': side,
            'decision_time': decision, 'context_asof_ms': context_asof,
            'context_clock_note': 'Historical context receipt cutoff reconstructed at +120s; not original sweep trace',
            'runtime_authority': 'NONE', 'execution_authority': 'NONE', 'eligible_for_execution': False,
            'economic_validation': False, 'order_writes': 0,
            'missing_evidence': ['historical_contemporaneous_book', 'historical_account_fee_receipt',
                                 'historical_demo_fills', 'historical_5m_receipt_times'],
            'timeline': timeline}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--project-root', type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument('--symbol', required=True)
    parser.add_argument('--side', choices=['long', 'short'], required=True)
    parser.add_argument('--decision-ms', type=int, required=True)
    parser.add_argument('--input', type=Path)
    parser.add_argument('--fetch-five-minute-bars', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    symbol = args.symbol.upper()
    if not symbol.isalnum() or not symbol.endswith('USDT'):
        raise ValueError('symbol_invalid')
    if args.decision_ms % 3600000 != 3599999:
        raise ValueError('closed_hour_boundary_required')
    requests = 0
    if args.input:
        rows = json.loads(args.input.read_text())
    elif args.fetch_five_minute_bars:
        query = urllib.parse.urlencode({'symbol': symbol, 'interval': '5m',
            'startTime': args.decision_ms+1-12*FIVE_MINUTES, 'limit': 24})
        with urllib.request.urlopen('https://fapi.binance.com/fapi/v1/klines?'+query, timeout=8) as response:
            raw = json.loads(response.read(1000000))
        rows = [{'open_time': r[0], 'open': r[1], 'high': r[2], 'low': r[3],
                 'close': r[4], 'close_time': r[6]} for r in raw]
        requests = 1
    else:
        raise ValueError('local_input_or_explicit_single_GET_required')
    result = run(args.project_root.resolve(), symbol, args.side, args.decision_ms, rows)
    result.update(fetched_at_ms=time.time_ns()//1000000, historical_kline_requests=requests)
    if args.output:
        _atomic_json(args.output, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
