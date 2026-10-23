"""Bounded source/consumer acceptance. Missing eligibility is visible, not hidden.

No writes, restarts or ledger schema mutation. Optional authenticated account
reads are explicitly requested and restricted to the existing Demo transport.
"""
import argparse
import json
from pathlib import Path
import time

MEMBERSHIP = 'research_lab/config/cpc_successor_coverage_membership_full_universe.json'
RESOURCES = 'research_lab/config/cpc_successor_coverage_resources_full_universe.json'
SOURCE = 'research_lab/runtime/entry_v2_coverage/status.json'
CONSUMER = 'execution_layer_v4/runtime/successor_demo_consumer_v2.json'


def bounded_load(path, limit=8*1024*1024):
    with path.open('rb') as stream:
        raw = stream.read(limit+1)
    if len(raw) > limit:
        raise ValueError('acceptance_file_exceeds_bound')
    return json.loads(raw)


def snapshot_checks(member, resources, source, consumer, at_ms, *, require_active=False):
    names = member['symbols']
    count = len(names)
    audit = source.get('audit', {})
    profile = source.get('resource_profile', {})
    inactive = source.get('inactive_symbols', {})
    active_names = set(names)-set(inactive)
    missing_closed = source.get('missing_current_closed_symbols')
    results = source.get('latest_results', {})
    latest_close = ((at_ms+1)//300000)*300000-1
    current_evaluations = {s:r for s,r in results.items() if s in active_names and r.get('close_time') == latest_close}
    latencies = sorted(r['close_to_evaluation_ms'] for r in current_evaluations.values()
                       if type(r.get('close_to_evaluation_ms')) is int)
    checks = dict(
        source_fresh=0 <= at_ms-source.get('generated_at_ms', 0) <= 20000,
        consumer_fresh=0 <= at_ms-consumer.get('generated_at_ms', 0) <= 10000,
        all_public_monitored=source.get('symbols') == names,
        source_seal=source.get('membership_sha256') == member['membership_sha256'],
        consumer_seal=consumer.get('membership_sha256') == member['membership_sha256'],
        consumer_count=consumer.get('symbol_count') == count,
        connected=source.get('connected') is True and source.get('subscription_acknowledged') is True,
        all_current_closes_seen=isinstance(missing_closed, list) and not (set(missing_closed)-set(inactive)),
        original_deadline=consumer.get('original_deadline_ms') == 15000
                          and resources.get('max_close_delay_ms') == 15000,
        resource_profile=profile == resources,
        audit_bounded=all(type(audit.get(k)) is int for k in ('uncommitted_rows', 'uncommitted_bytes'))
                      and 0 <= audit.get('uncommitted_rows', -1) <= resources['queue_rows']
                      and 0 <= audit.get('uncommitted_bytes', -1) <= resources['queue_bytes'],
        no_source_orders=source.get('orders_enabled') is False and source.get('exchange_writes') == 0,
        consumer_handoff=consumer.get('source_handoff_state') in ('CURRENT_OUTBOX_VALIDATED',
                        'WAITING_FIRST_PUBLISHED_PLAN', 'PUBLISHED_OUTBOX_NOT_YET_READ'),
        no_unsafe_reservations=not any(r.get('recovery_required') for r in consumer.get('active_reservations', [])))
    if require_active:
        checks['active_demo'] = consumer.get('state') == 'ACTIVE_DEMO' and consumer.get('orders_enabled') is True
    missing_context = source.get('missing_context_symbols', [])
    errors = source.get('context_errors', {})
    reason_counts = {}
    for reason in errors.values():
        reason_counts[str(reason)] = reason_counts.get(str(reason), 0)+1
    return dict(accepted=all(checks.values()), checks=checks, monitored_count=count,
                context_ready_count=count-len(missing_context), missing_context_symbols=missing_context,
                context_unavailable_reason_counts=reason_counts,
                pending_history_repairs=source.get('pending_history_repairs'),
                eligibility=source.get('symbol_eligibility'), inactive_symbols=inactive,
                unapproved_public_symbols=source.get('unapproved_public_symbols'),
                close_processing=dict(current_close_time=latest_close, current_evaluation_count=len(current_evaluations),
                    unevaluated_active_symbols=sorted(active_names-set(current_evaluations)),
                    measured_latency_count=len(latencies), max_close_to_evaluation_ms=max(latencies) if latencies else None,
                    p95_close_to_evaluation_ms=latencies[min(len(latencies)-1, int(.95*len(latencies)))] if latencies else None,
                    observed_within_original_15s=sum(0 <= value <= 15000 for value in latencies),
                    original_deadline_ms=15000), counters=source.get('counters'),
                source_health_state=source.get('health_state'), source_health_reasons=source.get('health_reasons'),
                audit=audit, admission=source.get('admission'), market_scheduler=source.get('market_scheduler'),
                source_age_ms=at_ms-source.get('generated_at_ms', 0),
                consumer_age_ms=at_ms-consumer.get('generated_at_ms', 0),
                active_reservations=consumer.get('active_reservations'), demo_quotes=consumer.get('demo_quotes'),
                recent_attempts=consumer.get('recent_attempts'), economic_validation=False)


def verify(root, *, require_active=False):
    from research_lab.cpc_successor_v1.full_universe_contract_v2 import validate_full_universe
    from research_lab.cpc_successor_v1.coverage_resources_v2 import resource_profile
    member, resources, source, consumer = (bounded_load(root/p) for p in (MEMBERSHIP, RESOURCES, SOURCE, CONSUMER))
    validate_full_universe(member)
    resource_profile(resources)
    return snapshot_checks(member, resources, source, consumer, int(time.time()*1000), require_active=require_active)


def account_read_diagnostic(result):
    """Bounded failure facts; no response body, signed URL or credentials."""
    import re
    error = result.get('error') if isinstance(result, dict) else None
    code = error.get('code') if isinstance(error, dict) else None
    if not (type(code) is int or isinstance(code, str) and re.fullmatch(r'[A-Za-z0-9_-]{1,64}', code)):
        code = 'UNAVAILABLE'
    status = result.get('http_status') if isinstance(result, dict) else None
    if type(status) is not int or not 100 <= status <= 599:
        status = None
    return dict(method='GET', path='/fapi/v2/account', http_status=status, error_code=code)


class DemoAccountReadUnavailable(ValueError):
    def __init__(self, result):
        super().__init__('authenticated_demo_account_unavailable')
        self.read_diagnostic = account_read_diagnostic(result)


def account_evidence(root):
    from decimal import Decimal
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
    client = DemoTransport(bounded_load(root/'execution_layer_v4/config/settings.json', 1024*1024))
    # Cold maintenance reads only: bounded transient GET retry, never POST/DELETE.
    with client.read_deadline(int(time.time()*1000)+5000):
        result = client.demo_get('/fapi/v2/account', signed=True)
    if result.get('ok') is not True:
        raise DemoAccountReadUnavailable(result)
    positions = [dict(symbol=r['symbol'], positionAmt=r['positionAmt'], isolated=r.get('isolated'),
                      leverage=r.get('leverage'), entryPrice=r.get('entryPrice'))
                 for r in result['data']['positions'] if Decimal(r['positionAmt']) != 0]
    protections = []
    for position in positions:
        with client.read_deadline(int(time.time()*1000)+5000):
            response = client.open_algo_orders(position['symbol'])
        if response.get('ok') is not True:
            raise ValueError('authenticated_demo_protection_unavailable')
        orders = response['data']
        if isinstance(orders, dict):
            orders = orders.get('orders', [])
        protections.append(dict(symbol=position['symbol'], orders=orders))
    return dict(environment='binance_futures_demo', exchange_writes=0, positions=positions,
                protection_orders=protections, account_positions_count=len(positions))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('/srv/ai-server/trading'))
    parser.add_argument('--require-active', action='store_true')
    parser.add_argument('--account', action='store_true')
    args = parser.parse_args()
    result = verify(args.root, require_active=args.require_active)
    if args.account:
        result['account'] = account_evidence(args.root)
    print(json.dumps(result))
    raise SystemExit(0 if result['accepted'] else 1)


if __name__ == '__main__':
    main()
