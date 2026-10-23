"""Cold BOME recovery evidence only; no exchange requests or live-state edits."""
import hashlib
import json
from pathlib import Path
import time

ROOT = Path('/mnt/SlotEng/Project/trading')
BASE = Path('/tmp/successor_post_clock_epoch_20261017')
CAPTURE = BASE/'heartbeat_20261019T1521_v1.json'
OUTPUT = BASE/'bome_recovery_20261019T1521_v1.json'


def read(path):
    assert path.stat().st_size <= 8*1024**2, 'bounded_read_required'
    raw = path.read_bytes()
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def main():
    capture, pin = read(CAPTURE)
    assert pin == '462136e286a96703ea5e31618eba626a30d7eaae378c041dfac8b3dd9b9a7550'
    now = int(time.time()*1000)
    files = {}
    for name in ('successor_demo_consumer_v2.json', 'positions_state.json',
                 'exchange_ui_snapshot.json', 'lifecycle_reconcile.json', 'profit_lock_mirror.json'):
        value, sha = read(ROOT/'execution_layer_v4/runtime'/name)
        if name == 'successor_demo_consumer_v2.json':
            selected = {k:value.get(k) for k in ('state', 'orders_enabled', 'generated_at_ms',
                        'active_reservations', 'latest_recovery_result', 'counters')}
        else:
            rows = []
            def walk(item, trail=''):
                if len(rows) >= 30: raise ValueError('BOME_evidence_row_bound')
                if isinstance(item, dict):
                    if item.get('symbol') == 'BOMEUSDT':
                        rows.append(dict(path=trail, row=item)); return
                    for key, child in item.items(): walk(child, trail+'/'+str(key))
                elif isinstance(item, list):
                    for index, child in enumerate(item): walk(child, trail+'/'+str(index))
            walk(value)
            selected = dict(meta={k:v for k,v in value.items() if not isinstance(v, (dict, list))},
                            exchange_status=value.get('exchange_status'), rows=rows)
        files[name] = dict(sha256=sha, selected=selected)
    code = ['execution_layer_v4/src/successor_dispatch_v2.py',
            'execution_layer_v4/src/successor_reservations_v2.py',
            'execution_layer_v4/successor_demo_gateway_v2.py']
    hashes = {name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in code}
    result = dict(observed_at_ms=now, previous_capture_sha256=pin, files=files,
                  source_hashes=hashes, exchange_requests=0, production_changes=0,
                  caution='Cached sequential reads, not new authenticated exchange request or atomic snapshot')
    with OUTPUT.open('x') as stream: json.dump(result, stream, sort_keys=True, indent=2)
    print(json.dumps(dict(path=str(OUTPUT), sha256=hashlib.sha256(OUTPUT.read_bytes()).hexdigest())))


if __name__ == '__main__': main()
