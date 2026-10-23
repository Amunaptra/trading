"""Previously queued STRK stop only; immutable source/path read, no API."""
import hashlib
import json
from pathlib import Path
import sys

CID='16ddfcb65b510b6893d36ae48c19a32d1f48b7fdbc1192d89030becac5411514'
PIN='4c4f67503ff53b39c24b0c043b631cb083cb0ae249d423d3164c74f66a7503f2'
STAGE=Path('/tmp/successor_strk_stop_20261019T0522')
PACK=Path('data_lake/research/successor_strk_stop_20261019T0522_v1')

def main():
    if '--capture' in sys.argv:
        sys.path.insert(0,'/tmp/successor_magma_stop_20261018')
        import capture_successor_post_clock_sources_20261017 as source
        import capture_successor_post_clock_public_paths_20261017 as forward
        raw=Path('/tmp/successor_post_clock_epoch_20261017/recorder_repair_before_20261019_v1.json').read_bytes()
        assert hashlib.sha256(raw).hexdigest()==PIN
        capture=json.loads(raw)
        rows=[r for r in capture['owners'] if r['candidate']==CID]
        assert len(rows)==1 and rows[0]['state']=='CLOSED'
        STAGE.mkdir(exist_ok=False)
        path=STAGE/'capture.json'
        path.write_text(json.dumps(dict(capture,owners=rows),indent=2,sort_keys=True))
        pin=hashlib.sha256(path.read_bytes()).hexdigest()
        source.main(capture_path=path,input_pin=pin,expected_count=1,stage=STAGE)
        forward.main(capture_path=path,input_pin=pin,stage=STAGE,archive_day='2026-10-19')
        return
    from tools.analyze_successor_post_clock_epoch_20261017 import analyze as cash
    from tools.analyze_successor_post_clock_sources_20261017 import analyze as source
    from tools.analyze_successor_post_clock_public_paths_20261017 import analyze as price_path
    from tools.decompose_retained_terminal_cash_20261018 import analyze as terminal
    raw=(PACK/'capture.json').read_bytes();capture=json.loads(raw)
    assert len(capture['owners'])==1 and capture['owners'][0]['candidate']==CID
    pin=hashlib.sha256(raw).hexdigest()
    originals=json.loads((PACK/'original_sources_v1.json').read_bytes())
    paths=json.loads((PACK/'public_paths_v1.json').read_bytes())
    result=dict(parent_sha256=PIN,capture_sha256=pin,cash=cash(capture,expected_count=1),
        source=source(capture,originals,expected_count=1,input_pin=pin),
        public_path=price_path(capture,originals,paths,expected_count=1,input_pin=pin),
        terminal_cash=terminal(capture),parent_alt_winner_open_unknown_incidents_retained=True,
        stop_selected_diagnostic_not_population=True,economic_cause_established=False,
        exchange_requests=0,production_changes=0)
    with (PACK/'analysis_v1.json').open('x') as f:json.dump(result,f,indent=2,sort_keys=True)
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
