import json
from decimal import Decimal as D
from pathlib import Path

P=Path('data_lake/research/successor_risk_exit_math_20261019_v1/exit_cash_population_20261019T1209_v2.json')

def test_complete_deduplicated_frozen_cohort_and_cash_identity():
    a=json.loads(P.read_bytes())
    assert a['closed_count']==81==len({r['candidate'] for r in a['rows']})
    assert a['groups']['all_closed']['verified_trigger_count']==81
    assert a['groups']['all_closed']['verified_actual_net']=='21.97880320'
    assert a['groups']['clean_closed']['count']==78
    assert a['groups']['excluded_closed']['count']==3
    assert a['owner_states']['FILLED']==a['owner_states']['ACCOUNT_RESET_UNRESOLVED']==1
    for g in a['groups'].values():
        reference=D(g['verified_trigger_reference_gross'])
        difference=D(g['verified_fill_difference'])
        fees=D(g['verified_fees']);net=D(g['verified_actual_net'])
        assert abs(reference+difference-fees-net)<D('1e-20')

def test_winners_stops_and_sealed_period_not_conflated_or_promoted():
    a=json.loads(P.read_bytes());g=a['groups']
    assert g['outcome_tp1']['count']==23 and g['outcome_stop']['count']==30
    assert g['outcome_profit_lock']['count']==28
    assert abs(D(g['outcome_tp1']['verified_fill_difference'])-D('-7.252803'))<D('1e-20')
    assert g['sealed_window_closed_entries_to_date']['count']==63
    assert not a['full_sealed_window_complete'] and not a['economic_cure_established']
    assert a['all_outcomes_open_unknown_incidents_retained']
    assert a['no_threshold_fit'] and a['production_reads']==a['exchange_requests']==0
