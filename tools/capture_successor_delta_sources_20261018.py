"""Freeze every new CLOSED owner, retaining winners; bounded original evidence."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_post_clock_delta_20261018')


def main():
    sys.path.insert(0,str(ROOT))
    import tools
    tools.__path__=[str(STAGE/'tools'),*tools.__path__]
    from tools.analyze_successor_post_clock_delta_20261018 import audit
    old=json.loads((STAGE/'baseline.json').read_text());current=json.loads((STAGE/'capture.json').read_text())
    results=audit(old,current)
    ids={r['candidate'] for r in results['new_closed_rows']}
    subset=dict(current,owners=[r for r in current['owners'] if r['candidate'] in ids])
    if len(subset['owners'])!=5:raise ValueError('frozen_new_five_required')
    path=STAGE/'delta_closed_capture_v1.json'
    raw=json.dumps(subset,sort_keys=True,indent=2).encode()
    if path.exists():
        if path.read_bytes()!=raw:raise ValueError('delta_capture_changed')
    else:
        with path.open('xb') as stream:stream.write(raw)
    spec=importlib.util.spec_from_file_location('locator',STAGE/'tools/capture_successor_post_clock_sources_20261017.py')
    locator=importlib.util.module_from_spec(spec);spec.loader.exec_module(locator)
    locator.main(capture_path=path,input_pin=hashlib.sha256(raw).hexdigest(),expected_count=5,stage=STAGE)


if __name__=='__main__':main()
