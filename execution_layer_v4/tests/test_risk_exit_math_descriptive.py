import copy
import json
from pathlib import Path
import pytest
from tools.analyze_successor_risk_exit_math_20261019 import payoff, build


def test_net_payoff_does_not_subtract_fees_twice():
    r=payoff([{'net':'2'},{'net':'-1'},{'net':'0'}])
    assert r['net']=='1' and r['wins']==1 and r['losses']==1 and r['flat']==1
    assert r['profit_factor']=='2'
    assert payoff([{'net':'0'}])['payoff_break_even_win_fraction'] is None


def frozen():
    return json.loads(Path('data_lake/research/successor_risk_exit_math_20261019_v1/capture.json').read_bytes())


def test_real_frozen_cash_and_all_states_preserved():
    r=build(frozen())
    assert r['all_current_closed']['count']==12
    assert r['all_current_closed']['net']=='1.08018818'
    assert r['actual_gross']=='2.18227000'
    assert r['actual_fees']=='1.10208182'
    assert r['full_capture_states']['FILLED']==6
    assert len(r['unresolved_all_epochs'])==1
    assert r['initial_risk_max']=='2.90565000'
    assert r['alternate_exit_replay_performed'] is False


def test_cash_tampering_fails_not_silently_excluded():
    c=copy.deepcopy(frozen())
    row=next(r for r in c['owners'] if r['state']=='CLOSED' and r['canonical']['symbol']=='AVAUSDT')
    row['canonical']['net_pnl_usdt']='0'
    with pytest.raises(ValueError,match='actual_cash_identity'):
        build(c)


def test_owned_management_branches_and_trigger_cash():
    from decimal import Decimal as D
    p=Path('data_lake/research/successor_risk_exit_math_20261019_v1/management_branches.json')
    events=json.loads(p.read_bytes())['events']
    expected={'RSRUSDT':('usdt_profit_lock','0.845664'),
              'STRKUSDT':('hard_profit_lock','0.83385')}
    owners={r['candidate']:r['owner'] for r in frozen()['owners']}
    for item in events:
        e=item['event'];owner=owners[item['owner']['candidate']]
        assert e['verified'] is True and e['applied'] is True
        assert e['reason']==expected[e['symbol']][0]
        assert e['verification']['order']['clientAlgoId']==e['clientAlgoId']
        assert any(o['clientOrderId']==e['clientAlgoId'] for o in owner['exit_orders'])
        cash=(D(owner['entry_order']['avgPrice'])-D(e['new_stop']))*D(owner['entry_order']['executedQty'])
        assert cash==D(expected[e['symbol']][1])
