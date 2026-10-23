"""Exact-clock observations and cash consistency, not a simulated fill claim."""
from decimal import Decimal as D
import json
from pathlib import Path

PACK=Path('data_lake/research/successor_ava_stop_20261019_v1')

def build(capture,windows):
    owner=capture['owners'][0]['owner']
    child=owner['exit_orders'][0]
    terminal=next(o['response'] for o in owner['exit_algo_observations']['observations'] if o['response'].get('actualOrderId'))
    trigger=terminal['triggerTime']
    assert terminal['workingType']=='MARK_PRICE'
    books=[r['record'] for r in windows['observations'] if 'stop_trigger' in r['windows']
           and r['record']['kind']=='received_demo_book']
    before=max((r for r in books if r['received_at_ms']<=trigger),key=lambda r:r['received_at_ms'])
    same_exchange=next(r for r in books if r['event']['E']==child['time'])
    for r in [before,same_exchange]:
        assert r['environment']=='binance_futures_demo'
        assert 0<=r['received_at_ms']-min(r['event']['E'],r['event']['T'])<=2000
        assert D(r['event']['b'])<=D(r['event']['a'])
    quantity=D(child['executedQty']);top=D(before['event']['A'])
    # A possible two-level cash allocation, not an observed trade-fill breakdown.
    assert 0<top<quantity
    compatible_cash=top*D(before['event']['a'])+(quantity-top)*D(same_exchange['event']['a'])
    assert compatible_cash==D(child['cumQuote'])
    return dict(candidate=windows['candidate'],entry_ms=windows['entry_ms'],trigger_ms=trigger,
        actual_child_ms=child['time'],trigger_to_child_ms=child['time']-trigger,
        stop_trigger=str(terminal['triggerPrice']),working_type=terminal['workingType'],
        before_trigger_book=before,same_child_exchange_clock_book=same_exchange,
        post_book_receipt_after_child_ms=same_exchange['received_at_ms']-child['time'],
        recorded_window_ask_min=str(min(D(r['event']['a']) for r in books)),
        recorded_window_ask_max=str(max(D(r['event']['a']) for r in books)),
        compatible_two_price_cash=str(compatible_cash),actual_exit_quote=str(child['cumQuote']),
        hypothetical_components_are_not_verified_trade_fills=True,
        exact_mark_trigger_tick_retained=False,alternate_exit_or_profitable_policy_proven=False,
        recorded_books_are_not_an_absence_proof=True,exchange_requests=0,production_changes=0)

def main():
    capture=json.loads((PACK/'capture.json').read_bytes())
    windows=json.loads((PACK/'demo_execution_windows_v1.json').read_bytes())
    result=build(capture,windows)
    with (PACK/'demo_execution_analysis_v1.json').open('x') as f:json.dump(result,f,indent=2,sort_keys=True)
    print(json.dumps({k:v for k,v in result.items() if not isinstance(v,dict)},indent=2))

if __name__=='__main__':main()
