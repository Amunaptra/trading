"""Offline reproduction: already-read terminal Algo details are not returned.

Synthetic terminal response is NOT evidence of Q's actual trigger time.
No DemoGateway constructor, credentials, real client or socket is used.
"""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import socket
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PINS = {
    'execution_layer_v4/successor_demo_gateway_v2.py':
        '1f89fb0e9abeaf9c4e637aff641773298da4c6e22ecd5d21e50f5bc975682c40',
    'execution_layer_v4/src/successor_reservations_v2.py':
        '25a4610a07f6bf6d018d9727b8309cc76c79c418a731a61d28dd9db9c465be15',
}


def reproduce():
    for relative, expected in PINS.items():
        if hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() != expected:
            raise ValueError('source_drift:' + relative)
    from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway
    capture = ROOT / 'data_lake/research/successor_q_stop_20261018_v1/capture.json'
    raw = capture.read_bytes()
    if hashlib.sha256(raw).hexdigest() != '34e155f296cb52aac984599ac9ffcf93799fae7cafe893c79f3faf906e98859a':
        raise ValueError('capture_pin')
    owner = json.loads(raw)['owners'][0]['owner']
    before = deepcopy(owner)
    legs = {r['algoId']: deepcopy(r) for r in owner['verified_protection']}
    stop = next(r for r in legs.values() if r['orderType'] == 'STOP_MARKET')
    child = owner['exit_orders'][0]
    # Sentinel deliberately arbitrary. No claim this was the real trigger time.
    sentinel_trigger_time = 123456789
    stop.update(algoStatus='FINISHED', actualOrderId=str(child['orderId']),
                actualQty=child['executedQty'], triggerTime=sentinel_trigger_time)
    calls = []

    class FakeClient:
        def demo_get(self, endpoint, params):
            calls.append(dict(endpoint=endpoint, params=params))
            if endpoint == '/fapi/v1/algoOrder':
                return dict(ok=True, data=deepcopy(legs[params['algoId']]))
            if endpoint == '/fapi/v1/order' and params['orderId'] == child['orderId']:
                return dict(ok=True, data=deepcopy(child))
            raise AssertionError('unexpected_fake_call')

    gateway = DemoGateway.__new__(DemoGateway)
    gateway.client = FakeClient()
    gateway.parallel = lambda jobs, **_: ({k: run() for k, run in jobs.items()}, {})
    gateway.lookup = lambda _: dict(status='NOT_FOUND')
    with patch.object(socket.socket, 'connect', side_effect=AssertionError('network_forbidden')):
        result = gateway.owned_exit_evidence(owner)
    assert owner == before
    assert result['orders'] == [child]
    assert set(result['owned_algo_ids']) == set(legs)
    assert 'triggerTime' not in json.dumps(result)
    assert set(result) == {'orders', 'owned_order_ids', 'owned_algo_ids'}
    assert all(r['algoStatus'] == 'NEW' and r['triggerTime'] == 0
               for r in owner['protection_history'])
    return dict(source_sha256=PINS, candidate=owner['candidate_id'],
                actual_saved_history='INITIAL_NEW_ONLY_WITH_TRIGGER_TIME_ZERO',
                synthetic_terminal_response_used=True,
                synthetic_trigger_time_is_not_actual_Q_evidence=True,
                fetched_terminal_detail_not_in_return=True,
                actual_exit_child_preserved=True, original_owner_not_mutated=True,
                mocked_reads=calls, real_exchange_requests=0,
                runtime_changes=0, economic_loss_cause_established=False,
                conclusion='TERMINAL_ALGO_FORENSIC_EVIDENCE_NOT_PROPAGATED',
                proposed_scope='Persist already-read bounded Algo observations with identity and observation clock; no extra GET/order/policy change')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = reproduce()
    with args.output.open('x') as stream:
        json.dump(result, stream, sort_keys=True, indent=2)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
