import json
from decimal import Decimal as D
from pathlib import Path


def test_strk_owned_quantized_original_stop_cash_not_profit_lock_move():
    p=Path('data_lake/research/successor_strk_stop_20261019T0522_v1')
    capture=json.loads((p/'capture.json').read_bytes())
    analysis=json.loads((p/'analysis_v1.json').read_bytes())
    owner=capture['owners'][0]['owner']
    stop=next(r for r in owner['protection_history'] if r['orderType']=='STOP_MARKET')
    terminal=analysis['terminal_cash']['closed'][0]['terminal'][0]
    assert stop['algoId']==terminal['algo_id']==1000000246300143
    assert terminal['child_order_id']==305756734 and terminal['trigger_to_child_ms']==1
    assert D(owner['original_stop_price'])==D('.06015')
    assert D(stop['triggerPrice'])==D('.0601')
    assert owner['exit_order']['executedQty']=='1662.5'
    assert stop['clientAlgoId'].startswith('v4stop_')
    q=D('1662.5');entry=D('.0597')
    raw=-q*(D('.06015')-entry)
    rounding=q*(D('.06015')-D('.0601'))
    assert raw+rounding-D('.09958374')==D('-.76458374')
    assert analysis['source']['all_original_predicates_reproduced']
    assert not analysis['public_path']['rows'][0]['public_base_reentry_at_closed_close']
    assert analysis['economic_cause_established'] is False


def test_post_capacity_repair_heartbeat_no_new_closed_payloads_or_errors():
    p=Path('data_lake/research/successor_risk_exit_math_20261019_v1')
    a=json.loads((p/'heartbeat_20261019T0522_analysis_v1.json').read_bytes())
    assert a['new_closed_count']==a['new_stop_count']==0
    s=a['recorder_status']
    assert s['writer_alive'] and s['error'] is None and s['active_gap'] is None
    assert s['counters'].get('writer_errors',0)==0
    assert s['recent_gaps'][0]['lost_record_count'] is None
    assert s['last_error']['imported_legacy_status'] is True
