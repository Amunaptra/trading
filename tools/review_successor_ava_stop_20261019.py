"""One newly closed AVA owner; never rescan old stops as new evidence."""
import hashlib
import json
from pathlib import Path
import sys

CID='bd9057088f2b565de733b0dca285b3236c8827b47cdfd70c9cd4fecdca000a68'
STAGE=Path('/tmp/successor_ava_stop_20261019')
PACK=Path('data_lake/research/successor_ava_stop_20261019_v1')

def main():
    if '--capture' in sys.argv:
        sys.path.insert(0,'/tmp/successor_magma_stop_20261018')
        import capture_successor_post_clock_sources_20261017 as source
        import capture_successor_post_clock_public_paths_20261017 as forward
        raw=Path('/tmp/successor_post_clock_epoch_20261017/heartbeat_20261019T0013_v1.json').read_bytes()
        assert hashlib.sha256(raw).hexdigest()=='66358647ba49a41654041afdd3d057cf169611d70830d2f802674d98be4d4255'
        capture=json.loads(raw)
        selected=[r for r in capture['owners'] if r['state']=='CLOSED']
        assert len(selected)==1 and selected[0]['candidate']==CID
        STAGE.mkdir(exist_ok=False)
        path=STAGE/'capture.json'
        path.write_text(json.dumps(dict(capture,owners=selected),sort_keys=True,indent=2))
        pin=hashlib.sha256(path.read_bytes()).hexdigest()
        source.main(capture_path=path,input_pin=pin,expected_count=1,stage=STAGE)
        forward.main(capture_path=path,input_pin=pin,stage=STAGE,archive_day='2026-10-18')
        return
    from tools.analyze_successor_post_clock_epoch_20261017 import analyze as cash
    from tools.analyze_successor_post_clock_sources_20261017 import analyze as source
    from tools.analyze_successor_post_clock_public_paths_20261017 import analyze as price_path
    from tools.decompose_retained_terminal_cash_20261018 import analyze as terminal
    raw=(PACK/'capture.json').read_bytes();capture=json.loads(raw)
    assert len(capture['owners'])==1 and capture['owners'][0]['candidate']==CID
    pin=hashlib.sha256(raw).hexdigest()
    sources=json.loads((PACK/'original_sources_v1.json').read_bytes())
    paths=json.loads((PACK/'public_paths_v1.json').read_bytes())
    result=dict(capture_sha256=pin,cash=cash(capture,expected_count=1),
        original_source=source(capture,sources,expected_count=1,input_pin=pin),
        public_path=price_path(capture,sources,paths,expected_count=1,input_pin=pin),
        terminal_cash=terminal(capture),economic_cause_established=False,
        exchange_requests=0,production_changes=0)
    with (PACK/'analysis_v1.json').open('x') as f:json.dump(result,f,indent=2,sort_keys=True)
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
