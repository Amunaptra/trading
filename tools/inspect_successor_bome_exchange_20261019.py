"""User-authorized exact BOME Demo reads; durable response evidence, no writes."""
from datetime import datetime, timezone
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import time

ROOT = Path('/srv/ai-server/trading')
CANDIDATE = '95cc0e33e2246d3700e060423755c2f79a0cf7e5808478fdd2fe7990cd4e5d00'
SYMBOL = 'BOMEUSDT'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--final-only', action='store_true')
    options = parser.parse_args()
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    status = json.loads((ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text())
    pid = status['demo_quotes']['price_evidence']['process_id']
    command = Path(f'/proc/{pid}/cmdline').read_bytes()
    assert b'execution_layer_v4.successor_demo_consumer_v2' in command
    settings = json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text())
    class ReadsOnly(DemoTransport):
        def _request(self, method, *args, **kwargs):
            if method.upper() != 'GET': raise ValueError('inspection_cannot_write_exchange')
            return super()._request(method, *args, **kwargs)
    client = ReadsOnly(settings)
    assert client.has_credentials()
    with sqlite3.connect((ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').as_uri()+'?mode=ro', uri=True) as db:
        raw = db.execute('SELECT payload FROM reservations WHERE candidate=?', (CANDIDATE,)).fetchone()[0]
    owner = json.loads(raw)
    assert owner['entry_order']['orderId'] == 227296804 and owner['symbol'] == SYMBOL
    folder = ROOT/'backups'/('bome_authorized_read_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    folder.mkdir()
    report = dict(candidate=CANDIDATE, symbol=SYMBOL, consumer_pid=pid,
                  captured_at_ms=int(time.time()*1000), owner=owner,
                  owner_sha256=hashlib.sha256(raw.encode()).hexdigest(), responses={}, exchange_writes=0)
    def get(label, path, params):
        value = client.demo_get(path, params)
        report['responses'][label] = dict(observed_at_ms=int(time.time()*1000), response=value)
        atomic(folder/'reads.json', report)
        print(json.dumps(dict(label=label, response=value)), flush=True)
        return value
    print(json.dumps(dict(evidence_folder=str(folder))), flush=True)
    get('position', '/fapi/v3/positionRisk', dict(symbol=SYMBOL))
    if options.final_only:
        get('stop', '/fapi/v1/algoOrder', dict(algoId=1000000246666931))
        get('operator_exit', '/fapi/v1/order', dict(symbol=SYMBOL, origClientOrderId='op_bome_pending_227296804_1'))
        get('open_orders', '/fapi/v1/openOrders', dict(symbol=SYMBOL))
        get('open_algos', '/fapi/v1/openAlgoOrders', dict(symbol=SYMBOL))
        return
    get('position_mode', '/fapi/v1/positionSide/dual', {})
    get('open_orders', '/fapi/v1/openOrders', dict(symbol=SYMBOL))
    get('open_algos', '/fapi/v1/openAlgoOrders', dict(symbol=SYMBOL))
    for name, identity in [('stop', 1000000246666931), ('target', 1000000246666938)]:
        algo = get(name, '/fapi/v1/algoOrder', dict(algoId=identity))
        actual = algo.get('data', {}).get('actualOrderId')
        if actual and str(actual).isdigit() and int(actual) > 0:
            get(name+'_child', '/fapi/v1/order', dict(symbol=SYMBOL, orderId=int(actual)))
    get('emergency_exit', '/fapi/v1/order', dict(symbol=SYMBOL, origClientOrderId='sv2exit_227296804'))
    get('stop_client_child', '/fapi/v1/order', dict(symbol=SYMBOL, origClientOrderId='v4stop_BOMEUSDT_e69a4d562059'))
    print(json.dumps(dict(evidence_folder=str(folder), exchange_writes=0,
                         requests=len(report['responses']))), flush=True)


if __name__ == '__main__': main()
