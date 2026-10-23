import hashlib
import json
from pathlib import Path

from tools.analyze_successor_post_clock_epoch_20261017 import analyze
from tools.review_successor_delta_after_evidence_20261019 import classify_finalization


def test_four_genuine_new_closes_not_prior_nxpc_replay():
    p = Path('data_lake/research/successor_risk_exit_math_20261019_v1')
    raw = (p / 'heartbeat_20261019T0312_v1.json').read_bytes()
    assert hashlib.sha256(raw).hexdigest() == 'bbc119ddb2c2dd9b5eef5e9cfcc1107902f4a810d673e26900513f56a8986657'
    current = json.loads(raw)
    previous = json.loads((p / 'heartbeat_20261019T0215_v1.json').read_bytes())
    classified = classify_finalization(previous, current)
    assert len(classified['newly_observed_canonical_close_candidates']) == 4
    assert classified['previously_observed_canonical_closed_now_owner_finalized'] == []
    closes = [r for r in current['owners'] if r['state'] == 'CLOSED']
    checked = analyze(dict(current, owners=closes), expected_count=4)
    assert checked['all_post_repair_account_cash']['net_excluding_funding'] == '-2.23811042'
    assert next(r for r in checked['rows'] if r['symbol'] == 'PENDLEUSDT')['net'] == '0.60317568'


def test_arc_original_stop_filled_and_cleanup_incident_preserved():
    p = Path('data_lake/research/successor_three_stops_20261019T0312_v1')
    capture = json.loads((p / 'capture.json').read_bytes())
    a = json.loads((p / 'analysis_v1.json').read_bytes())
    arc = next(r for r in capture['owners'] if r['owner']['symbol'] == 'ARCUSDT')
    owner = arc['owner']
    stop = next(r['response'] for r in owner['exit_algo_observations']['observations']
                if r['response'].get('actualOrderId'))
    assert stop['algoId'] == 1000000246249634
    assert str(stop['actualOrderId']) == str(owner['exit_order']['orderId'])
    assert owner['exit_progress']['closure_ready'] and owner['exit_progress']['flat']
    assert owner['exit_progress']['remaining_quantity'] == '0'
    assert owner['execution_incident']['stage'] == 'VERIFY_OWNED_FLAT_CLEANUP'
    assert arc['canonical']['evaluation_eligible'] is False
    assert a['original_source']['all_original_predicates_reproduced']
    assert a['public_path']['groups']['actual_demo_stop']['public_closed_base_reentry'] == 1
    assert a['economic_cause_established'] is False
