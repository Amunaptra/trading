from decimal import Decimal as D
import pytest
from research_lab.cpc_successor_v1.risk_budget_math_research_v1 import size_under_assumptions


def inputs():
    # Synthetic round numbers only; no sealed outcome used to select a budget.
    return dict(side='long',entry_bound='100',source_stop='99',adverse_exit_bound='99',
                entry_fee_rate='0',exit_fee_rate='0',fixed_cost_allowance='0',
                total_loss_budget='1',notional_ceiling='100',quantity_step='.001',
                min_quantity='.001',min_notional='5')


def test_wider_stop_reduces_size_without_moving_stop():
    a=inputs();narrow=size_under_assumptions(**a)
    a.update(source_stop='97',adverse_exit_bound='97')
    wide=size_under_assumptions(**a)
    assert narrow['quantity']=='1'
    assert wide['quantity']=='0.333'
    assert wide['unchanged_source_stop']=='97'
    assert D(wide['modeled_all_in_loss'])<=1


def test_costs_and_worse_fill_consume_budget_before_sizing():
    a=inputs();a.update(entry_fee_rate='.0005',exit_fee_rate='.0005',
                       fixed_cost_allowance='.05',adverse_exit_bound='98.9')
    r=size_under_assumptions(**a)
    assert D(r['quantity'])<1
    assert D(r['modeled_all_in_loss'])<=1
    assert r['execution_authority']=='NONE' and r['exchange_gap_guarantee'] is False


def test_short_symmetric_loss_and_fees():
    a=inputs();a.update(side='short',source_stop='101',adverse_exit_bound='101.1',
                       entry_fee_rate='.0005',exit_fee_rate='.0005')
    r=size_under_assumptions(**a)
    assert D(r['adverse_exit_price_loss'])>D(r['stop_trigger_loss'])
    assert D(r['modeled_all_in_loss'])<=1


def test_no_rounding_up_to_exchange_minimum():
    a=inputs();a.update(total_loss_budget='.01',min_notional='5')
    assert size_under_assumptions(**a)['status']=='NO_FEASIBLE_QUANTITY'


@pytest.mark.parametrize('change',[{'adverse_exit_bound':'100.5'}, {'source_stop':'101'},
    {'entry_fee_rate':'NaN'}, {'quantity_step':'0'}])
def test_bad_assumptions_refused(change):
    a=inputs();a.update(change)
    with pytest.raises(ValueError):size_under_assumptions(**a)
