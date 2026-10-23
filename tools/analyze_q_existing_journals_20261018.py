"""Exact Q journal joins and clock separation; no hypothetical economic cure."""
from datetime import datetime
from decimal import Decimal
import hashlib
import json
from pathlib import Path

PACK = Path('data_lake/research/successor_q_stop_20261018_v1')


def main():
    raw = (PACK / 'existing_journal_terminal_search_v1.json').read_bytes()
    search = json.loads(raw)
    owner = json.loads((PACK / 'capture.json').read_bytes())['owners'][0]['owner']
    child = owner['exit_orders'][0]
    records = [json.loads(match['record']) for journal in search['journals']
               for match in journal['matches']]
    stop_id = 'v4stop_QUSDT_e79d2f5be78f'
    target_id = 'v4tp1_QUSDT_e79d2f5be78f'
    posts = {r['params']['clientAlgoId']: r for r in records
             if r.get('method') == 'POST' and r.get('path') == '/fapi/v1/algoOrder'}
    assert set(posts) == {stop_id, target_id}
    for cid, trigger in ((stop_id, '0.133818'), (target_id, '0.142959')):
        r = posts[cid]
        assert r['ok'] and r['response_data']['algoStatus'] == 'NEW'
        assert r['params']['workingType'] == 'MARK_PRICE'
        assert Decimal(r['params']['quantity']) == Decimal(child['executedQty'])
        assert Decimal(r['params']['triggerPrice']) == Decimal(trigger)
        assert r['response_data']['createTime'] < child['time']
    fills = [r for r in records if r.get('order_id') == child['orderId']]
    assert len(fills) == 2 and {r['event'] for r in fills} == {'entry_fill', 'partial_exit'}
    assert len({r['trade_id'] for r in fills}) == 1  # two labels, NOT two fills
    for r in fills:
        assert Decimal(r.get('fill_price', r.get('exit_price'))) == Decimal(child['avgPrice'])
        assert Decimal(r['realized_pnl_usdt']) == Decimal('-3.29985300')
        intent_ms = int(datetime.fromisoformat(r['nearest_intent_at']).timestamp()*1000)
        field = 'nearest_intent_to_fill_latency_ms' if r['event'] == 'entry_fill' else 'nearest_intent_to_exit_latency_ms'
        assert r[field] == child['time']-intent_ms == 1457331
    terminal_stop = [r for r in records if isinstance(r.get('response_data'), dict)
                     and r['response_data'].get('clientAlgoId') == stop_id
                     and (r['response_data'].get('triggerTime', 0) or
                          r['response_data'].get('actualOrderId'))]
    assert not terminal_stop
    result = dict(search_sha256=hashlib.sha256(raw).hexdigest(),
        bounded_bytes_read=sum(r['bytes_read'] for r in search['journals']),
        matched_rows=len(records), distinct_exit_fills=1,
        stop_exchange_create_after_entry_ms=posts[stop_id]['response_data']['createTime']-owner['entry_order']['time'],
        tp_exchange_create_after_entry_ms=posts[target_id]['response_data']['createTime']-owner['entry_order']['time'],
        entry_intent_to_exit_fill_ms=1457331,
        mislabeled_entry_fill_is_owned_exit=True,
        telemetry_latency_is_not_entry_submission_latency=True,
        terminal_stop_details_recovered=False, absence_outside_searched_tails_inferred=False,
        actual_trigger_to_fill_ms=None, economic_loss_cause_established=False,
        real_exchange_requests=0, runtime_changes=0)
    with (PACK / 'existing_journal_clock_analysis_v1.json').open('x') as stream:
        json.dump(result, stream, sort_keys=True, indent=2)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
