import copy
import json
from pathlib import Path
from decimal import Decimal as D
import pytest
from tools.analyze_ava_demo_execution_windows_20261019 import build

P=Path('data_lake/research/successor_ava_stop_20261019_v1')
def inputs():
    return json.loads((P/'capture.json').read_bytes()),json.loads((P/'demo_execution_windows_v1.json').read_bytes())

def test_terminal_mark_trigger_and_actual_quote_consistency():
    result=build(*inputs())
    assert result['trigger_to_child_ms']==16
    assert result['post_book_receipt_after_child_ms']==207
    assert result['actual_exit_quote']=='99.68238000'
    assert result['compatible_two_price_cash']=='99.68238000'
    assert result['hypothetical_components_are_not_verified_trade_fills'] is True
    assert result['exact_mark_trigger_tick_retained'] is False

def test_changed_cash_is_not_silently_explained():
    c,w=inputs();c=copy.deepcopy(c)
    c['owners'][0]['owner']['exit_orders'][0]['cumQuote']='100'
    with pytest.raises(AssertionError):build(c,w)

def test_source_decision_and_owned_cash_checks_retained():
    a=json.loads((P/'analysis_v1.json').read_bytes())
    assert a['original_source']['all_original_predicates_reproduced'] is True
    assert a['cash']['rows'][0]['cash_and_owned_exit_verified'] is True
    assert a['cash']['rows'][0]['net']=='-1.06569913'
    assert a['cash']['rows'][0]['exit_fill_minus_owned_trigger_cash']=='0.31188000'
    assert a['economic_cause_established'] is False

def test_all_window_pointers_distinct_and_owner_not_joined_by_symbol_only():
    c,w=inputs()
    pointers={(r['pointer']['path'],r['pointer']['offset']) for r in w['observations']}
    assert len(pointers)==len(w['observations'])
    cid=c['owners'][0]['candidate']
    near_stop=[r['record'] for r in w['observations'] if 'stop_trigger' in r['windows']]
    assert all(cid in r['owner_candidates'] for r in near_stop)
    assert all(r['record'].get('complete_ticks') is not True for r in w['observations'])
