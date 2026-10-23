"""Pure authenticated-account/ledger proof for a paused, write-locked refresh.

Already accepted, full-size protected fills can survive a consumer child
refresh: exchange stop/TP remain active, SQLite ownership and intents remain.
Unknown entries, partial exits, foreign/manual inventory or missing legs cannot.
This predicate grants no entry/exchange write authority.
"""
from decimal import Decimal


def verified_boundary(rows, account, allowed_candidates=None):
    if account.get('environment') != 'binance_futures_demo' or account.get('exchange_writes') != 0:
        raise ValueError('authenticated_demo_boundary_required')
    positions = account.get('positions', [])
    if account.get('account_positions_count') != len(positions) or len(rows) != len(positions):
        raise ValueError('unowned_or_missing_position')
    symbols = {p['symbol']: p for p in positions}
    if len(symbols) != len(positions) or len({r['symbol'] for r in rows}) != len(rows):
        raise ValueError('one_owned_position_per_symbol_required')
    proof = []
    for row in rows:
        candidate = row['candidate_id']
        if allowed_candidates is not None and candidate not in allowed_candidates:
            raise ValueError('new_reservation_during_paused_refresh')
        if row.get('state') != 'FILLED' or any(row.get(k) for k in (
                'recovery_failure', 'protection_verification_failed', 'emergency_exit_attempted')):
            raise ValueError('unsafe_reservation_no_refresh')
        entry = row.get('entry_order') or {}
        intent = row.get('intent') or {}
        position = symbols.get(row['symbol'])
        if position is None or intent.get('entry_order_id') != entry.get('orderId'):
            raise ValueError('durable_entry_intent_required')
        amount = Decimal(str(position['positionAmt']))
        if (amount == 0 or abs(amount) != Decimal(str(entry['executedQty']))
                or (amount > 0) != (entry.get('side') == 'BUY')
                or position.get('isolated') is not True):
            raise ValueError('full_owned_isolated_fill_required')
        registry = {r['algoId']: r for r in row.get('verified_protection', []) + row.get('protection_history', [])}
        legs = next((p['orders'] for p in account.get('protection_orders', []) if p['symbol'] == row['symbol']), [])
        owned = []
        for leg in legs:
            saved = registry.get(leg.get('algoId'))
            if not saved:
                continue
            kind = leg.get('orderType', leg.get('type'))
            if (leg.get('algoStatus') != 'NEW' or leg.get('reduceOnly') not in (True, 'true')
                    or leg.get('symbol') != row['symbol'] or leg.get('positionSide', 'BOTH') != 'BOTH'
                    or leg.get('side') != ('SELL' if amount > 0 else 'BUY')
                    or Decimal(str(leg.get('quantity', 0))) != abs(amount)
                    or leg.get('clientAlgoId') != saved.get('clientAlgoId')
                    or kind != saved.get('orderType', saved.get('type'))
                    or Decimal(str(leg.get('triggerPrice', 0))) != Decimal(str(saved.get('triggerPrice', 0)))):
                continue
            owned.append((kind, leg['algoId']))
        stops = [identity for kind, identity in owned if kind == 'STOP_MARKET']
        targets = [identity for kind, identity in owned if kind in ('TAKE_PROFIT_MARKET', 'TAKE_PROFIT')]
        if not stops or not targets:
            raise ValueError('exact_owned_stop_and_target_required')
        proof.append(dict(candidate_id=candidate, symbol=row['symbol'], entry_order_id=entry['orderId'],
                          quantity=str(abs(amount)), stop_ids=stops, target_ids=targets))
    return proof
