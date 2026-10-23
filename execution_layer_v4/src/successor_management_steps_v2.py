"""Bounded successor stop management using the existing V4 lock and journal.

No new writer/service/config. Safety-close and rejected-protection recovery keep
the established legacy path; only durable normal stop movement uses short steps.
Each symbol releases the lock. Entry's existing +/-20s corridor stays reserved.
"""
from contextlib import contextmanager
from decimal import Decimal
import signal
import sqlite3
import time

from .lifecycle_publication_guard import ReadEpoch, SnapshotSuperseded, fingerprint
from .successor_reservations_v2 import SuccessorReservations
from .successor_stop_moves_v2 import submit_once
from .successor_v4_intent_v2 import same_exchange_entry_price

BUDGET_SECONDS = 15


def refresh_owned_stop(manager, original, history, owner, live):
    """Post-action projection only; use exact owned NEW history, no new API GET."""
    plan = original.get('plan_snapshot') or original.get('source_plan') or original.get('plan') or {}
    entry = owner['entry_order']
    amount = manager.dec(live['positionAmt'])
    if (plan.get('candidate_id') != owner['candidate_id'] or plan.get('entry_order_id') != entry['orderId']
            or live['symbol'] != entry['symbol'] or live.get('positionSide', 'BOTH') != 'BOTH'
            or (amount > 0) != (entry['side'] == 'BUY') or not 0 < abs(amount) <= manager.dec(entry['executedQty'])
            or not same_exchange_entry_price(live['entryPrice'], entry['avgPrice'], entry_order=entry)):
        raise ValueError('post_action_stop_owner_changed')
    registry = {r['algoId']:r for r in owner.get('protection_history', [])+owner.get('verified_protection', [])}
    stops = []
    for row in manager.response_rows(history):
        saved = registry.get(row.get('algoId'))
        if (saved is None or row.get('algoStatus') != 'NEW' or row.get('symbol') != entry['symbol']
                or row.get('side') != ('SELL' if amount > 0 else 'BUY')
                or row.get('positionSide', 'BOTH') != 'BOTH' or row.get('reduceOnly') not in (True, 'true')
                or row.get('orderType', row.get('type')) != 'STOP_MARKET'
                or row.get('clientAlgoId') != saved.get('clientAlgoId')
                or manager.dec(row.get('triggerPrice')) != manager.dec(saved.get('triggerPrice'))
                or manager.dec(row.get('quantity')) != manager.dec(saved.get('quantity'))
                or manager.dec(row.get('quantity')) < abs(amount)):
            continue
        stops.append(row)
    if not stops: raise ValueError('post_action_owned_new_stop_not_verified')
    stops.sort(key=lambda r:manager.dec(r['triggerPrice']), reverse=amount > 0)
    result = dict(original)
    result['protection'] = dict(original.get('protection') or {}, stop_orders=stops,
                                current_stop=stops[0]['triggerPrice'])
    return result


class StopStepDeadline(BaseException):
    """Must escape transport's catch(Exception), leaving a durable unknown POST."""


@contextmanager
def bounded_deadline(seconds=BUDGET_SECONDS):
    previous_handler = signal.getsignal(signal.SIGALRM)
    def expired(*_): raise StopStepDeadline()
    signal.signal(signal.SIGALRM, expired)
    previous_timer = signal.setitimer(signal.ITIMER_REAL, seconds)
    started = time.monotonic()
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous_handler)
        delay, interval = previous_timer
        if delay:
            signal.setitimer(signal.ITIMER_REAL, max(.001, delay-(time.monotonic()-started)), interval)


def eligible(manager, settings, rows, errors):
    cfg = settings.get('profit_lock_mirror') or {}
    if (errors or not rows or len(rows) > 10
            or not settings.get('apply_stop_update_enabled') or not cfg.get('apply_stop_update')
            or cfg.get('cancel_old_stop_after_verified_update')
            or settings.get('working_type', 'MARK_PRICE') != 'MARK_PRICE'):
        return False
    for row in rows:
        meta = row.get('plan_meta') or {}
        rec = (row.get('profit_lock') or {}).get('recommended_stop_update') or {}
        if (meta.get('engine') != 'cpc_successor_entry_v2' or not meta.get('candidate_id')
                or type(meta.get('entry_order_id')) is not int
                or row.get('management_legacy_required')
                or (row.get('llm_invalidation_guard') or {}).get('active')
                or ((cfg.get('tp2_capture') or {}).get('enabled') and (row.get('lifecycle') or {}).get('tp2_hit'))
                or rec.get('emergency_close')
                or manager.target_stop_already_breached(row.get('side'),
                    manager.dec(row.get('effective_stop_breach'), '0'), manager.dec(row.get('markPrice'), '0'))):
            return False
    return True


def execute_stop_step(manager, settings, row, ticks):
    """Caller holds the same V4 lock and a checked source/owner read epoch."""
    symbol, side = row['symbol'], row['side']
    result = dict(event_type='profit_lock.bounded_stop_step', created_at=manager.utc_now(),
        symbol=symbol, ok=False, applied=False, budget_seconds=BUDGET_SECONDS)
    client = manager.BinanceClient(settings)
    if not client.has_credentials(): return dict(result, reason='missing_binance_api_credentials')
    try:
        with bounded_deadline():
            recovered = manager.recover_successor_stop_move(settings, row, client)
            if recovered is not None:
                return dict(result, **{k:v for k,v in recovered.items() if k != 'event_type'},
                    reason='exact_pending_stop_recovery')
            rec = (row.get('profit_lock') or {}).get('recommended_stop_update')
            if not rec: return dict(result, reason='no_new_stop_recommendation')
            live = manager.live_position_context(client, symbol, side)
            if not live.get('ok'):
                return dict(result, reason=live.get('reason'), authenticated_flat=manager.position_confirmed_flat(live))
            mark = manager.dec(live['markPrice'], '0')
            tick = (ticks.get(symbol) or {}).get('tick_size', Decimal('0'))
            stop = manager.round_price(manager.dec(rec['new_stop'], '0'), tick, 'up' if side == 'long' else 'down')
            if (manager.target_stop_already_breached(side, manager.dec(row.get('effective_stop_breach'), '0'), mark)
                    or manager.target_stop_already_breached(side, stop, mark)):
                return dict(result, reason='fresh_mark_requires_safety_path', requires_legacy=True)
            if not manager.stop_improves(side, stop, manager.dec(row.get('current_stop'), '0'), mark, tick):
                return dict(result, reason='rounded_stop_no_longer_improves')
            path = manager.successor_stop_ledger_path(settings)
            if not path.is_file(): return dict(result, reason='existing_successor_owner_database_required')
            request = dict(symbol=symbol, side='SELL' if side == 'long' else 'BUY', type='STOP_MARKET',
                triggerPrice=manager.fmt(stop), workingType='MARK_PRICE', positionSide='BOTH',
                quantity=manager.fmt(abs(manager.dec(live['quantity']))), reduceOnly='true')
            meta = row['plan_meta']
            cid, submit, verification = submit_once(client, SuccessorReservations(path),
                candidate_id=meta['candidate_id'], entry_order_id=meta['entry_order_id'],
                request=request, position=live['row'])
            return dict(result, reason=rec.get('reason'), clientAlgoId=cid, submit=submit,
                verification=verification, new_stop=request['triggerPrice'],
                old_stop=row.get('current_stop'), ok=verification['ok'], applied=verification['ok'],
                cancel_old_skipped_reason='existing_stop_retention_policy_unchanged')
    except StopStepDeadline:
        return dict(result, reason='bounded_stop_step_deadline', recovery_status='EXACT_CID_RECOVERY_NEXT_CYCLE')
    except (ValueError, KeyError, TypeError, ArithmeticError, OSError, sqlite3.Error) as exc:
        return dict(result, reason=type(exc).__name__, recovery_status='PENDING_UNRESOLVED_KEEP_EXISTING_STOP')


def run_steps(manager, settings, rows, ticks, expected_sources, ledger_path, event_path):
    """Independent version-checked lock sections, never a group-sized lock hold."""
    results = []
    for row in rows:
        epoch = ReadEpoch(expected_sources, ledger_path)
        try:
            with epoch.publish():
                started = time.monotonic()
                if any(fingerprint(path) != old for path, old in expected_sources.items()):
                    raise SnapshotSuperseded('stop_step_source_changed')
                if not manager.management_write_admitted(time.time(), BUDGET_SECONDS):
                    result = dict(symbol=row['symbol'], event_type='profit_lock.bounded_stop_step',
                        created_at=manager.utc_now(), ok=False, applied=False, reason='DEFERRED_CLOSE_CORRIDOR',
                        budget_seconds=BUDGET_SECONDS)
                else:
                    result = execute_stop_step(manager, settings, row, ticks)
                result['lock_section_seconds'] = round(time.monotonic()-started, 4)
                manager.append_jsonl(event_path, [result])
                results.append(result)
        except SnapshotSuperseded as exc:
            results.append(dict(symbol=row['symbol'], event_type='profit_lock.bounded_stop_step',
                ok=False, applied=False, reason=str(exc), exchange_post_not_attempted=True))
        finally:
            epoch.close()
        # Legacy safety actions are never forced inside the short stop deadline.
        # They receive their established 60s admission/alarm and a new epoch.
        if results[-1].get('requires_legacy'):
            fallback = ReadEpoch(expected_sources, ledger_path)
            try:
                with fallback.publish():
                    if any(fingerprint(path) != old for path, old in expected_sources.items()):
                        raise SnapshotSuperseded('safety_step_source_changed')
                    updates, status = manager.apply_prepared_management(settings, [row], ticks, [])
                    if not updates:
                        updates = [dict(symbol=row['symbol'], event_type='profit_lock.bounded_stop_fallback',
                            ok=False, applied=False, reason=status)]
                    manager.append_jsonl(event_path, updates); results.extend(updates)
            except SnapshotSuperseded as exc:
                results.append(dict(symbol=row['symbol'], ok=False, applied=False, reason=str(exc)))
            finally:
                fallback.close()
    return results
