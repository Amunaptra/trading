"""Unique-evidence wrapper for paused, real Demo short/long/protection fault tests.

Uses the established exchange E2E probe and its owned exit/flat/leg cleanup.
Only synthetic test plans are adapted; natural entry policy is never changed.
"""
import argparse
from decimal import Decimal, ROUND_DOWN, ROUND_UP
import json
from pathlib import Path
import sys


def long_plan(plan, quote, tick):
    from research_lab.cpc_successor_v1.signal_plan_v2 import candidate_identity, digest
    if plan.get('synthetic_test') is not True or plan.get('economic_validation') is not False:
        raise ValueError('synthetic_engineering_plan_only')
    value = dict(plan)
    entry = Decimal(quote['best_ask'])
    tick = Decimal(tick)
    if entry <= 0 or tick <= 0:
        raise ValueError('test_quote_tick_invalid')
    stop = (entry*Decimal('.99')/tick).to_integral_value(rounding=ROUND_DOWN)*tick
    target = (entry*Decimal('1.02')/tick).to_integral_value(rounding=ROUND_UP)*tick
    value.update(side='long', entry_reference=str(entry), stop_price=str(stop),
                 target_price=str(target+Decimal('1e-17')),
                 frozen_breakout_level=str(entry*Decimal('.995')),
                 candidate_id=candidate_identity(value['symbol'], 'long', value['close_time']),
                 source_evidence_id=digest(quote),
                 join_evidence_id=digest(['controlled-full-universe-long', value['close_time']]))
    value.pop('plan_hash', None)
    value['plan_hash'] = digest(value)
    return value


def cleanup_owned_test(instance):
    """Best-effort exact cleanup after probe errors, NEVER repeat an exit write.

    Caller holds the shared V4 lock. Unknown/unprotected states are left to the
    durable safety recovery path and remain paused, never asserted as flat.
    """
    from execution_layer_v4.successor_demo_gateway_v2 import data
    plan = getattr(instance, 'full_test_plan', None)
    if not plan:
        return dict(status='NO_TEST_PLAN_CREATED', exchange_writes=0)
    rows = [r for r in instance.ledger.active() if r['candidate_id'] == plan['candidate_id']]
    still_active = bool(rows)
    if not rows:
        preserved = getattr(instance, 'full_test_owned_row', None)
        if not preserved:
            return dict(status='NO_ACTIVE_OWNED_TEST_RESERVATION', exchange_writes=0)
        rows = [preserved]
    if len(rows) != 1 or rows[0].get('state') != 'FILLED' or not rows[0].get('verified_protection'):
        return dict(status='UNKNOWN_OR_UNPROTECTED_REQUIRES_DURABLE_RECOVERY', exchange_writes=0)
    row = rows[0]
    gateway = instance.gateway
    position = gateway.position(row['symbol'])
    if not still_active and Decimal(position['positionAmt']) != 0:
        return dict(status='CLOSED_TEST_LEDGER_NONFLAT_NO_SECOND_EXIT', exchange_writes=0)
    remaining = abs(Decimal(position['positionAmt']))
    original_quantity = Decimal(row['entry_order']['executedQty'])
    partial_recovery = (0 < remaining < original_quantity or remaining == 0
                        and row.get('exit_progress', {}).get('partial_exit') is True)
    if still_active and partial_recovery:
        # Partial reduction is NOT permission to submit the original quantity.
        # Authenticate only durable owned Algo->child IDs, conserve original
        # fill and use production remainder recovery. Never adopt a manual exit.
        if (row.get('signal_plan', {}).get('synthetic_test') is not True
                or row.get('candidate_id') != plan.get('candidate_id')):
            raise ValueError('exact_partial_engineering_owner_required')
        witness = gateway.owned_exit_evidence(row)
        saved = instance.ledger.save_exit_progress(candidate_id=plan['candidate_id'],
                                                   position=position, exit_evidence=witness)
        if Decimal(position['positionAmt']) != 0:
            close = gateway.emergency_close(row['entry_order'], position, exit_evidence=witness,
                claim_submit=lambda:instance.ledger.claim_emergency_exit(plan['candidate_id']))
            if not close.get('verified'):
                return dict(status='OWNED_PARTIAL_EXIT_UNVERIFIED_NO_RETRY', close=close)
        # Capacity release requires exact parent/child cleanup, new flatness
        # and aggregate exits. A late fill or missing evidence still fails.
        witness = gateway.cleanup_owned_protection(saved)
        witness['cleanup_verified'] = True
        flat = gateway.position(row['symbol'])
        closure = instance.ledger.save_closure(candidate_id=plan['candidate_id'],
                                               position=flat, exit_evidence=witness)
        return dict(status='OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED', closure=closure,
                    flat=flat, partial_exit_recovery=True, remaining_owned_algo_ids=[])
    if Decimal(position['positionAmt']) == 0:
        exit_order = gateway.find_exit(row)
        if not exit_order:
            return dict(status='FLAT_EXIT_IDENTITY_UNKNOWN_NO_CLOSURE_CLAIM', exchange_writes=0)
    else:
        close = gateway.emergency_close(row['entry_order'], position,
            claim_submit=lambda:instance.ledger.claim_emergency_exit(plan['candidate_id']))
        if not close.get('verified'):
            return dict(status='OWNED_EXIT_UNVERIFIED_NO_RETRY', close=close)
        position, exit_order = close['position'], close['order']
    closure = instance.ledger.save_closure(candidate_id=plan['candidate_id'], position=position, exit_order=exit_order) if still_active else 'ALREADY_RECORDED_NOT_REWRITTEN'
    orders = data(gateway.client.open_algo_orders(row['symbol']))
    if isinstance(orders, dict):
        orders = orders.get('orders', [])
    owned = {r['algoId'] for r in row['verified_protection']}
    attempted = getattr(instance, 'full_test_cancel_attempts', set())
    instance.full_test_cancel_attempts = attempted
    for leg in orders:
        if leg['algoId'] in owned and leg['algoId'] not in attempted:
            attempted.add(leg['algoId'])
            gateway.client.cancel_algo_order(symbol=row['symbol'], algo_id=leg['algoId'])
    remaining = data(gateway.client.open_algo_orders(row['symbol']))
    if isinstance(remaining, dict):
        remaining = remaining.get('orders', [])
    remaining_ids = [r['algoId'] for r in remaining if r['algoId'] in owned]
    return dict(status='OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED' if not remaining_ids else 'FLAT_OWN_LEG_CANCEL_UNCERTAIN_NO_RETRY',
                closure=closure, flat=position, exit_order=exit_order, remaining_owned_algo_ids=remaining_ids)


def main():
    from tools.successor_writer_namespace import require_manager_namespace
    require_manager_namespace()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--side', choices=('short', 'long'), default='short')
    parser.add_argument('--symbol', choices=('BRUSDT', 'ETHUSDT'), default='ETHUSDT')
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--reject-protection-test', action='store_true')
    parser.add_argument('--read-recovery', action='store_true')
    args = parser.parse_args()
    from tools import test_successor_br_protection_demo as probe
    from execution_layer_v4.successor_demo_gateway_v2 import milliseconds
    report = args.report.resolve()
    if report.parent != (probe.ROOT/'research_lab/reports').resolve() or report.suffix != '.json' or report.exists():
        raise ValueError('new_exact_report_under_reports_required')
    if args.read_recovery:
        from tools.test_successor_read_recovery_demo import RecoveryTestConsumer
        base = RecoveryTestConsumer
    else:
        base = probe.Consumer
    instances = []

    class FullUniverseTestConsumer(base):
        def __init__(self, *pos, **options):
            super().__init__(*pos, **options)
            instances.append(self)
            self.full_test_cancel_attempts = set()
            original_cancel = self.gateway.client.cancel_algo_order
            def tracked_cancel(*pos, **options):
                if options.get('algo_id') is not None:
                    self.full_test_cancel_attempts.add(options['algo_id'])
                return original_cancel(*pos, **options)
            self.gateway.client.cancel_algo_order = tracked_cancel
            market = self.gateway.market
            def bootstrap_market(symbol, **kw):
                if kw.get('deadline_ms') is None:
                    kw['deadline_ms'] = milliseconds()+5000
                return market(symbol, **kw)
            self.gateway.market = bootstrap_market

        def prepare_and_dispatch(self, plan, **options):
            if args.side == 'long':
                quote = self.gateway.market(plan['symbol'], not_before_ms=plan['prepared_at_ms'],
                                            deadline_ms=plan['expires_at_ms'])
                adapted = long_plan(plan, quote, self.gateway.symbol_ticks[plan['symbol']])
                # Established probe owns this mutable synthetic object for
                # lookup, closure and evidence. Never adapt a natural plan.
                plan.clear()
                plan.update(adapted)
            self.full_test_plan = dict(plan)
            result = super().prepare_and_dispatch(plan, **options)
            if result.get('status') == 'PROTECTED_OPEN':
                rows = [r for r in self.ledger.active() if r['candidate_id'] == plan['candidate_id']]
                if len(rows) == 1:
                    self.full_test_owned_row = rows[0]
            return result

    original_atomic = probe.atomic
    def unique_report(path, value):
        if Path(path).parent == probe.ROOT/'research_lab/reports':
            value = dict(value, full_universe_engineering_test=True, test_side=args.side,
                         evidence_report=str(report))
            return original_atomic(report, value)
        return original_atomic(path, value)
    probe.Consumer = FullUniverseTestConsumer
    probe.atomic = unique_report
    probe.REPORT = report
    sys.argv = [sys.argv[0], '--symbol', args.symbol]
    if args.reject_protection_test:
        sys.argv.append('--reject-protection-test')
    # The old probe retains its exact source-close+15s, existing lock, <=100
    # allocator and protection/owned emergency close. No bypass or retry added.
    try:
        probe.main()
    except Exception as exc:
        cleanup = dict(status='PROBE_ERROR_BEFORE_CONSUMER_CREATED')
        if instances:
            try:
                from tools.repair_successor_velvet_incident import maintenance_lock
                with maintenance_lock():
                    if instances[0].activation().get('orders_enabled') is not False:
                        raise ValueError('natural_entries_must_remain_paused_before_test_cleanup')
                    cleanup = cleanup_owned_test(instances[0])
            except Exception as recovery_exc:
                cleanup = dict(status='CLEANUP_UNVERIFIED_ENTRIES_REMAIN_PAUSED', error_type=type(recovery_exc).__name__)
        try:
            evidence = json.loads(report.read_text()) if report.is_file() else {}
            unique_report(report, dict(evidence, test_error_type=type(exc).__name__, post_error_cleanup=cleanup,
                                       natural_entries_enabled=False, economic_validation=False))
        except Exception:
            # Broken report storage must not prevent owned cleanup above.
            pass
        print(json.dumps(dict(status='TEST_FAILED_NO_SUCCESS_CLAIM', error_type=type(exc).__name__,
                              cleanup=cleanup, natural_entries_enabled=False)), flush=True)
        raise
    # Additional assertions are deliberately AFTER the existing owned cleanup.
    # A missing recovery injection cannot strand a valid protected test entry.
    evidence = json.loads(report.read_text())
    instance = instances[0]
    account = instance.gateway.account()
    positions = [dict(symbol=r['symbol'], positionAmt=r['positionAmt']) for r in account['positions']
                 if Decimal(r['positionAmt']) != 0]
    evidence.update(post_test_account_positions=positions, post_test_account_flat=not positions,
                    account_read_environment=account['environment'])
    unique_report(report, evidence)
    if args.read_recovery:
        recovery = evidence['entry_result'].get('read_recovery_proof', {})
        if recovery.get('local_read_timeout_injected') != 1 or recovery.get('local_missing_ws_injected') != 1:
            raise ValueError('post_cleanup_read_recovery_injection_not_proven')
    if evidence.get('flat', {}).get('positionAmt') is None or Decimal(evidence['flat']['positionAmt']) != 0:
        raise ValueError('post_cleanup_exact_test_symbol_flat_required')


if __name__ == '__main__':
    main()
