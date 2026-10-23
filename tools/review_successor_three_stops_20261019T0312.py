"""Bounded immutable source review of three newly finalized stops only."""
import hashlib
import json
from pathlib import Path
import sys

PIN = 'bbc119ddb2c2dd9b5eef5e9cfcc1107902f4a810d673e26900513f56a8986657'
STAGE = Path('/tmp/successor_three_stops_20261019T0312')
PACK = Path('data_lake/research/successor_three_stops_20261019T0312_v1')
CIDS = {'7e028fdce7ad1085112a3d1906cdcc21d6ad305614543752fa49d44504243804',
        'bfe1a7147a201dfdb7f3346a2757e8a9a6623d9a16e61d0892550a7c21267394',
        'ff4d478683051d8a43fb119e1c3ca30ce2c3db9588b3e14ae88d0e09b744f460'}

def main():
    if '--capture' in sys.argv:
        sys.path.insert(0, '/tmp/successor_magma_stop_20261018')
        import capture_successor_post_clock_sources_20261017 as source
        import capture_successor_post_clock_public_paths_20261017 as forward
        raw = Path('/tmp/successor_post_clock_epoch_20261017/heartbeat_20261019T0312_v1.json').read_bytes()
        assert hashlib.sha256(raw).hexdigest() == PIN
        capture = json.loads(raw)
        rows = [r for r in capture['owners'] if r['candidate'] in CIDS]
        assert len(rows) == 3 and all(r['state'] == 'CLOSED' for r in rows)
        STAGE.mkdir(exist_ok=False)
        path = STAGE / 'capture.json'
        path.write_text(json.dumps(dict(capture, owners=rows), sort_keys=True, indent=2))
        pin = hashlib.sha256(path.read_bytes()).hexdigest()
        source.main(capture_path=path, input_pin=pin, expected_count=3, stage=STAGE)
        forward.main(capture_path=path, input_pin=pin, stage=STAGE, archive_day='2026-10-19')
        return
    from tools.analyze_successor_post_clock_epoch_20261017 import analyze as cash
    from tools.analyze_successor_post_clock_sources_20261017 import analyze as source
    from tools.analyze_successor_post_clock_public_paths_20261017 import analyze as paths
    from tools.decompose_retained_terminal_cash_20261018 import analyze as terminal
    raw = (PACK / 'capture.json').read_bytes()
    capture = json.loads(raw)
    assert {r['candidate'] for r in capture['owners']} == CIDS
    pin = hashlib.sha256(raw).hexdigest()
    originals = json.loads((PACK / 'original_sources_v1.json').read_bytes())
    forward = json.loads((PACK / 'public_paths_v1.json').read_bytes())
    result = dict(parent_sha256=PIN, capture_sha256=pin,
                  cash=cash(capture, expected_count=3),
                  original_source=source(capture, originals, expected_count=3, input_pin=pin),
                  public_path=paths(capture, originals, forward, expected_count=3, input_pin=pin),
                  terminal_cash=terminal(capture),
                  parent_winner_open_unknown_and_incident_preserved=True,
                  economic_cause_established=False, exchange_requests=0, production_changes=0)
    with (PACK / 'analysis_v1.json').open('x') as f:
        json.dump(result, f, indent=2, sort_keys=True)
    print(json.dumps(result, indent=2))

if __name__ == '__main__':
    main()
