"""Analyze new closed cohort and recover existing Public paths, no API."""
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
    from tools.analyze_successor_post_clock_sources_20261017 import analyze as source_analysis
    from tools.analyze_successor_post_clock_public_paths_20261017 import analyze as path_analysis
    final=STAGE/'analysis_v1.json'
    if final.exists():raise ValueError('immutable_result')
    old_raw=(STAGE/'baseline.json').read_bytes();new_raw=(STAGE/'capture.json').read_bytes()
    if hashlib.sha256(old_raw).hexdigest()!='0fae1969808df0c6528e84355f402bf2d646fe3a539cd55611f5f81892f92de3':raise ValueError('baseline_pin')
    if hashlib.sha256(new_raw).hexdigest()!='601c1cafc7684fef1c362fe7e02e4a1a13cec4d8bdef353aa5fa5ac7c4bc5bc5':raise ValueError('current_pin')
    cash=audit(json.loads(old_raw),json.loads(new_raw))
    subset_raw=(STAGE/'delta_closed_capture_v1.json').read_bytes();subset=json.loads(subset_raw)
    if {r['candidate'] for r in subset['owners']}!={r['candidate'] for r in cash['new_closed_rows']}:raise ValueError('whole_delta_identity')
    input_pin=hashlib.sha256(subset_raw).hexdigest()
    originals=json.loads((STAGE/'original_sources_v1.json').read_text())
    sources=source_analysis(subset,originals,expected_count=5,input_pin=input_pin)
    spec=importlib.util.spec_from_file_location('path_capture',STAGE/'tools/capture_successor_post_clock_public_paths_20261017.py')
    locator=importlib.util.module_from_spec(spec);spec.loader.exec_module(locator)
    if not (STAGE/'public_paths_v1.json').exists():
        locator.main(capture_path=STAGE/'delta_closed_capture_v1.json',input_pin=input_pin,stage=STAGE)
    forwards=json.loads((STAGE/'public_paths_v1.json').read_text())
    paths=path_analysis(subset,originals,forwards,expected_count=5,input_pin=input_pin)
    output=dict(cash=cash,sources=sources,public_paths=paths,
                capture_sha256=hashlib.sha256(new_raw).hexdigest(),subset_sha256=input_pin,
                originals_sha256=hashlib.sha256((STAGE/'original_sources_v1.json').read_bytes()).hexdigest(),
                public_paths_sha256=hashlib.sha256((STAGE/'public_paths_v1.json').read_bytes()).hexdigest(),
                exchange_requests=0,runtime_changes=0,financial_writes=0,economic_cure_established=False)
    with final.open('x') as stream:json.dump(output,stream,sort_keys=True,indent=2)
    print(json.dumps(dict(new_closed_summary=cash['new_closed_summary'],source_outcomes=sources['outcomes'],public_groups=paths['groups'])))


if __name__=='__main__':main()
