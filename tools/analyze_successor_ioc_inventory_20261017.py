"""Frozen IOC inventory identity audit; never invents an unfilled trade's PnL."""
import argparse
from datetime import datetime
from decimal import Decimal
import hashlib
import json
from pathlib import Path

from research_lab.cpc_successor_v1.signal_plan_v2 import digest, validate_signal_plan

INVENTORY_SHA = 'bc239c5a7437b3f291d055bb653fac9eb960fff32ed475ec05a990adc1908f4d'
SELECTION_SHA = 'bf1b1a7bd690fbf473caf3459ab820a26afe54d525cdfe67835a74cce47979c6'


def analyze(inventory, selection):
    if (inventory.get('source') != 'MODE_RO_QUERY_ONLY_LEDGER_TRANSACTION'
            or inventory.get('current_authenticated_exchange_audit') is not False
            or any(inventory.get(k) != 0 for k in ('exchange_requests','financial_writes','runtime_changes'))):
        raise ValueError('read_only_inventory_required')
    states = inventory['state_counts']; rows = inventory['zero_fill_rows']
    if (not states or any(type(n) is not int or n < 0 for n in states.values())
            or sum(states.values()) > 10000 or len(rows) > 1000
            or len(rows) != states.get('TERMINAL_ZERO_FILL', 0)
            or len(rows) != inventory['zero_fill_count']):
        raise ValueError('complete_bounded_state_inventory')
    chosen = selection['rows']
    if len(chosen) != selection['count'] or len({r['candidate'] for r in chosen}) != len(chosen) or not chosen:
        raise ValueError('unique_nonempty_selection')
    clocks = [r['contract']['source_clock'] for r in chosen]
    if any(type(c) is not int or c % 300000 != 299999 for c in clocks):
        raise ValueError('selection_clock')
    lower, upper = min(clocks), max(clocks)
    asof = int(datetime.fromisoformat(inventory['captured_at']).timestamp()*1000)
    identities = set(); window_rows = []; output = []
    for row in rows:
        plan, binding = row['source_plan'], row['binding']
        if validate_signal_plan(plan):
            raise ValueError('original_signal_plan_invalid')
        cid = row['candidate']
        if cid in identities:
            raise ValueError('duplicate_candidate')
        identities.add(cid)
        if (row['state'] != 'TERMINAL_ZERO_FILL' or plan['candidate_id'] != cid
                or row['symbol'] != plan['symbol'] or row['plan_hash'] != plan['plan_hash']
                or binding['candidate_id'] != cid or binding['signal_plan_hash'] != plan['plan_hash']
                or binding['binding_hash'] != digest({k:v for k,v in binding.items() if k != 'binding_hash'})
                or binding['environment'] != 'binance_futures_demo'
                or binding['close_time'] != plan['close_time'] or plan['close_time'] > asof):
            raise ValueError('source_binding_identity')
        request = binding['entry_request']
        if (request['symbol'] != row['symbol'] or request['type'] != 'LIMIT'
                or request['timeInForce'] != 'IOC'
                or request['side'] != ('BUY' if plan['side'] == 'long' else 'SELL')
                or request['newClientOrderId'] != 'csv2_'+cid[:30]
                or not all(Decimal(request[k]).is_finite() and Decimal(request[k]) > 0 for k in ('quantity','price'))):
            raise ValueError('original_ioc_request_identity')
        item = dict(candidate=cid, symbol=row['symbol'], side=plan['side'], close_time=plan['close_time'],
                    archived_authenticated_order=row['entry_order'] is not None,
                    counterfactual_profitability='UNKNOWN_NOT_SIMULATED')
        output.append(item)
        if lower <= plan['close_time'] <= upper:
            window_rows.append(item)
    archived = sum(r['archived_authenticated_order'] for r in output)
    if archived != inventory['stored_zero_fill_order_count']:
        raise ValueError('archived_order_count')
    return dict(
        state_counts=states, all_ledger_owners=sum(states.values()),
        selected_closed_cohort_count=len(chosen),
        source_close_window_start=lower, source_close_window_end=upper,
        recorded_zero_fill_count=len(output), archived_zero_fill_order_count=archived,
        zero_fill_orders_in_selected_source_window=window_rows,
        zero_fill_orders_in_selected_source_window_count=len(window_rows),
        rows=output, hypothesis='IOC_FILL_VERSUS_ZERO_FILL_SELECTION',
        conclusion='RECORDED_ZERO_FILL_DROPOUT_NOT_OBSERVED_IN_SELECTED_WINDOW' if not window_rows else 'PRICE_PATH_COMPARISON_REQUIRED',
        absent_reservations_explained=False, historical_ledger_genesis_proved=False,
        expected_return_identified=False, economic_cure=False, runtime_changes=0,
    )


def main():
    parser = argparse.ArgumentParser()
    for k in ('inventory','selection','output'):
        parser.add_argument('--'+k, type=Path, required=True)
    args = parser.parse_args()
    raw = {}
    for k, expected in (('inventory', INVENTORY_SHA), ('selection', SELECTION_SHA)):
        path = getattr(args, k)
        if path.stat().st_size > 16*1024*1024:
            raise ValueError('input_bound')
        raw[k] = path.read_bytes()
        if hashlib.sha256(raw[k]).hexdigest() != expected:
            raise ValueError('frozen_input_pin:'+k)
    result = analyze(json.loads(raw['inventory']), json.loads(raw['selection']))
    result['input_sha256'] = {k:hashlib.sha256(v).hexdigest() for k,v in raw.items()}
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','zero_fill_orders_in_selected_source_window')}, sort_keys=True))


if __name__ == '__main__':
    main()
