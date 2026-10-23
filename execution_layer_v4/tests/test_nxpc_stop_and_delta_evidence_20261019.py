import json
from pathlib import Path
from tools.review_successor_delta_after_evidence_20261019 import classify_finalization

def test_alt_pending_finalization_not_double_counted_as_new_canonical_close():
    p=Path('data_lake/research/successor_risk_exit_math_20261019_v1')
    previous=json.loads((p/'heartbeat_20261019T0013_v1.json').read_bytes())
    current=json.loads((p/'heartbeat_20261019T0111_v1.json').read_bytes())
    c=classify_finalization(previous,current)
    assert c['newly_finalized_owner_count']==5
    assert len(c['newly_observed_canonical_close_candidates'])==4
    assert c['previously_observed_canonical_closed_now_owner_finalized']==[
        'c924a70ac1870584ec06018380a88c914954c2e3a11750cea01cd20e6dd5efc8']

def test_new_nxpc_source_cash_and_stop_identity():
    p=Path('data_lake/research/successor_nxpc_stop_20261019_v1')
    a=json.loads((p/'analysis_v1.json').read_bytes())
    c=json.loads((p/'capture.json').read_bytes())
    row=a['cash']['rows'][0]
    assert row['symbol']=='NXPCUSDT' and row['side']=='short'
    assert row['net']=='-1.34536850'
    assert row['exit_fill_minus_owned_trigger_cash']=='0E-8'
    assert a['original_source']['all_original_predicates_reproduced'] is True
    owner=c['owners'][0]['owner']
    stop=next(r['response'] for r in owner['exit_algo_observations']['observations'] if r['response'].get('actualOrderId'))
    assert stop['algoId']==1000000246143322
    assert owner['exit_orders'][0]['time']-stop['triggerTime']==1
    assert a['economic_cause_established'] is False
