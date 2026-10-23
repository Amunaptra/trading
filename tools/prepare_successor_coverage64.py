"""Read-only universe/history selection. Writes only two proposed artifacts.

No order/settings changes. Retain the deployed32; lexical quantiles of canonical
history-eligible Public/Demo perpetual overlap, never outcomes or signal scores.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time

from research_lab.alpha_program_v1.shared_public_store import SharedPublicStore
from research_lab.cpc_successor_v1.entry_context_v2 import capture_closed_context
from research_lab.cpc_successor_v1.causal_structure import MINIMUM_1H_BARS, HOUR_MS
from research_lab.cpc_successor_v1.run_entry_feed_v2 import select_pilot
from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport

ROOT = Path('/srv/ai-server/trading')


def main():
    at = int(time.time()*1000)
    decision = at//HOUR_MS*HOUR_MS-1
    old = json.loads((ROOT/'research_lab/config/cpc_successor_coverage_membership_v2_1.json').read_text())
    settings = json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text())
    client = DemoTransport(settings)
    response = client.demo_get('/fapi/v1/exchangeInfo', signed=False)
    if response.get('ok') is not True:
        raise ValueError('demo_exchange_info_unavailable')
    demo = {r['symbol'] for r in response['data']['symbols'] if r.get('status') == 'TRADING'
            and r.get('contractType') == 'PERPETUAL' and r.get('quoteAsset') == 'USDT'}
    with SharedPublicStore(ROOT, readonly=True) as store:
        universe = store.state_get('public_universe')
        _, limit = select_pilot(universe, 32, at)
        rows = store.db.execute("SELECT symbol,count(DISTINCT event) FROM observations "
            "WHERE kind='klines' AND event>=? AND event<=? "
            "AND json_extract(payload,'$.received_at_ms')<=? GROUP BY symbol",
            (decision-(MINIMUM_1H_BARS-1)*HOUR_MS, decision, at)).fetchall()
    eligible = sorted(s for s,n in rows if n == MINIMUM_1H_BARS and s in demo
                      and s in universe['symbols'] and s not in old['symbols'])
    if len(eligible) < 32:
        raise ValueError('coverage64_eligible_pool_too_small')
    preferred = [eligible[i*len(eligible)//32] for i in range(32)]
    checked, selected = [], []
    # For each deterministic quantile start, walk forward on actual context
    # failure. This is data eligibility, NOT profit/volume/strategy selection.
    for preferred_symbol in preferred:
        offset = eligible.index(preferred_symbol)
        for symbol in eligible[offset:]+eligible[:offset]:
            if symbol in selected:
                continue
            try:
                capture_closed_context(ROOT, symbol, decision, at)
            except (ValueError, OSError) as exc:
                checked.append(dict(symbol=symbol, eligible=False, reason=type(exc).__name__))
                continue
            selected.append(symbol)
            checked.append(dict(symbol=symbol, eligible=True))
            break
        else:
            raise ValueError('coverage64_canonical_context_pool_exhausted')
    now = int(time.time()*1000)
    if now//HOUR_MS*HOUR_MS-1 != decision:
        raise ValueError('selection_hour_changed_retry')
    if len(old['symbols']) != 32 or not set(old['symbols']).issubset(universe['symbols']):
        raise ValueError('parent32_public_drift')
    body = dict(schema_version='CPCSuccessorCoverageMembershipV2',
        symbols=sorted(old['symbols']+selected), retained_symbols=sorted(old['symbols']),
        added_symbols=sorted(selected), parent_membership_sha256=old['membership_sha256'],
        source_received_at_ms=universe['received_at_ms'], selected_at_ms=now,
        selection='RETAIN_DEPLOYED32_PLUS32_HISTORY_DEMO_ELIGIBLE_LEXICAL_QUANTILES',
        universe_sha256=hashlib.sha256(json.dumps(universe['symbols']).encode()).hexdigest(),
        host_weight_limit=limit, runtime_authority='NONE', execution_authority='NONE',
        eligible_for_execution=False, orders_enabled=False,
        selection_evidence=dict(canonical_decision_time=decision, required_1h_bars=MINIMUM_1H_BARS,
            demo_trading_perpetual_checked_at_ms=at, eligible_pool_count=len(eligible),
            actual_new32_context_ready=True, not_performance_selected=True))
    body['membership_sha256'] = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    report = dict(verified_at=datetime.now(timezone.utc).isoformat(), parent_count=32,
        public_count=len(universe['symbols']), demo_count=len(demo), eligible_pool=len(eligible),
        retained_not_in_demo=sorted(set(old['symbols'])-demo), context_checks=checked,
        membership_sha256=body['membership_sha256'], exchange_writes=0)
    reports = ROOT/'research_lab/reports'
    (reports/'successor_coverage64_membership_proposed.json').write_text(json.dumps(body, indent=2))
    (reports/'successor_coverage64_selection_live.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report))


if __name__ == '__main__':
    main()
