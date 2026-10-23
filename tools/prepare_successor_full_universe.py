"""Propose ALL canonical Public symbols; never filter watch scope by eligibility.

Collector cache is OS-read-only; Demo metadata uses one anonymous GET. Only the
explicit proposal directory is written. No execution policy or account changes.
"""
import argparse
from collections import Counter
from dataclasses import asdict
import json
import os
from pathlib import Path
import sys
import time


def eligibility_evidence(store, symbols, demo_symbols, at_ms):
    from research_lab.cpc_successor_v1.causal_structure import MINIMUM_1H_BARS, HOUR_MS
    decision = at_ms // HOUR_MS * HOUR_MS - 1
    first = decision - (MINIMUM_1H_BARS - 1) * HOUR_MS
    rows = []
    for symbol in symbols:
        count, earliest, latest = store.db.execute(
            "SELECT count(DISTINCT event),min(event),max(event) FROM observations "
            "WHERE kind='klines' AND symbol=? AND event>=? AND event<=? "
            "AND json_extract(payload,'$.received_at_ms')<=?",
            (symbol, first, decision, at_ms)).fetchone()
        history_ready = count == MINIMUM_1H_BARS and earliest == first and latest == decision
        reasons = []
        if symbol not in demo_symbols:
            reasons.append('DEMO_TRADING_PERPETUAL_UNSUPPORTED')
        if not history_ready:
            reasons.append('CANONICAL_CLOSED_1H_HISTORY_INSUFFICIENT_OR_GAPPED')
        rows.append(dict(symbol=symbol, monitored=True, demo_supported=symbol in demo_symbols,
                         closed_1h_count=count, required_1h_bars=MINIMUM_1H_BARS,
                         latest_closed_1h_ms=latest, canonical_history_ready=history_ready,
                         preparation_eligible=not reasons, reason_codes=reasons,
                         context_computation='VERIFIED_IN_WORKER_NOT_CLAIMED_BY_COUNT'))
    return dict(at_ms=at_ms, canonical_decision_time=decision, symbols=rows,
                monitored_count=len(rows), preparation_eligible_count=sum(not r['reason_codes'] for r in rows),
                reason_counts=dict(Counter(code for r in rows for code in r['reason_codes'])),
                excluded_from_watch_count=0, historical_jsonl_scans=0, exchange_writes=0)


def load_staged_code(code_root):
    """Load ONLY proposal primitives into this disposable read-only process."""
    import importlib
    import importlib.util
    importlib.import_module('research_lab.cpc_successor_v1')
    for leaf in ('full_universe_contract_v2', 'coverage_resources_v2'):
        path = code_root/'research_lab/cpc_successor_v1'/f'{leaf}.py'
        if not path.is_file():
            raise ValueError('staged_proposal_primitive_missing:'+leaf)
        name = 'research_lab.cpc_successor_v1.'+leaf
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)


def write_proposal(path, value):
    pending = path.with_name(path.name+'.proposed-pending')
    with pending.open('w', encoding='utf-8') as stream:
        os.chmod(pending, 0o600)
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.flush()
        os.fsync(stream.fileno())
    pending.replace(path)


def prepare(root, at_ms=None, *, code_root=None):
    if code_root is not None:
        load_staged_code(code_root)
    from research_lab.alpha_program_v1.shared_public_store import SharedPublicStore
    from research_lab.cpc_successor_v1.full_universe_contract_v2 import full_universe_membership, digest, validate_full_universe
    from research_lab.cpc_successor_v1.coverage_resources_v2 import CoverageResourcesFull
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
    at_ms = int(time.time()*1000) if at_ms is None else at_ms
    settings = json.loads((root/'execution_layer_v4/config/settings.json').read_text())
    client = DemoTransport(settings)
    response = client.demo_get('/fapi/v1/exchangeInfo', signed=False)
    if response.get('ok') is not True:
        raise ValueError('demo_exchange_info_unavailable_no_proposal')
    demo = {r['symbol'] for r in response['data']['symbols'] if r.get('status') == 'TRADING'
            and r.get('contractType') == 'PERPETUAL' and r.get('quoteAsset') == 'USDT'}
    with SharedPublicStore(root, readonly=True) as store:
        with store.snapshot_read():
            universe = store.state_get('public_universe')
            manifest = full_universe_membership(universe, at_ms)
            manifest['demo_compatible_symbols'] = sorted(set(manifest['symbols']) & demo)
            manifest['demo_checked_at_ms'] = at_ms
            manifest['symbol_eligibility'] = {s:dict(
                demo_compatibility='SUPPORTED' if s in demo else 'UNSUPPORTED',
                reason_codes=[] if s in demo else ['demo_symbol_not_tradeable'])
                for s in manifest['symbols']}
            manifest['membership_sha256'] = digest({k:v for k,v in manifest.items() if k != 'membership_sha256'})
            validate_full_universe(manifest)
            evidence = eligibility_evidence(store, manifest['symbols'], demo, at_ms)
    resources = asdict(CoverageResourcesFull(symbols=len(manifest['symbols'])))
    market = dict(schema_version='CPCSuccessorMarketSchedulerPolicyV2FullUniverse',
                  policy_id='cpc_successor_full_universe_market_20261006',
                  runtime_authority='NONE', execution_authority='NONE', orders_enabled=False,
                  eligible_for_execution=False, max_inflight=4, max_pending=1024,
                  max_captures_per_minute=64, diagnostic_notional_usdt=100.0)
    evidence.update(membership_sha256=manifest['membership_sha256'], demo_count=len(demo),
                    source_received_at_ms=universe['received_at_ms'])
    return manifest, resources, market, evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('/srv/ai-server/trading'))
    parser.add_argument('--out-dir', type=Path, required=True)
    parser.add_argument('--code-root', type=Path,
                        help='Read two staged proposal modules, without installing runtime code.')
    args = parser.parse_args()
    sys.path.insert(0, str(args.root))
    values = prepare(args.root, code_root=args.code_root)
    args.out_dir.mkdir(parents=True, exist_ok=False)
    names = ('cpc_successor_coverage_membership_full_universe.json',
             'cpc_successor_coverage_resources_full_universe.json',
             'cpc_successor_market_scheduler_full_universe.json', 'eligibility_evidence.json')
    for name, value in zip(names, values):
        write_proposal(args.out_dir/name, value)
    print(json.dumps({k: values[-1][k] for k in ('monitored_count', 'preparation_eligible_count',
          'reason_counts', 'excluded_from_watch_count', 'membership_sha256', 'exchange_writes')}))


if __name__ == '__main__':
    main()
