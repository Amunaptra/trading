"""NAS replay proof and current financial/runtime boundary observation."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
import unittest

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_post_clock_sources_20261017')
PACK=STAGE/'data_lake/research/successor_post_clock_epoch_20261017_v1'
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]


def main():
    output=STAGE/'proof_v2.json'
    if output.exists(): raise ValueError('new_proof_output')
    spec=importlib.util.spec_from_file_location('guard','/tmp/successor_quote_lifetime_docs_20261017/pack/code/publish_successor_quote_lifetime_docs_20261017.py')
    guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard);guard.guards()
    PACK.mkdir(parents=True,exist_ok=True)
    mapping={ROOT/'data_lake/research/successor_post_clock_epoch_20261017_v1/capture_v1.json':PACK/'capture_v1.json',
             STAGE/'original_sources_v1.json':PACK/'original_sources_v1.json',STAGE/'public_paths_v1.json':PACK/'public_paths_v1.json'}
    for source,dest in mapping.items():
        if dest.exists() and guard.sha(dest)!=guard.sha(source): raise ValueError('staged_fixture_conflict')
        if not dest.exists():shutil.copy2(source,dest)
    suite=unittest.defaultTestLoader.loadTestsFromNames(['tools.test_successor_post_clock_sources_20261017','tools.test_successor_post_clock_public_paths_20261017'])
    tests=unittest.TextTestRunner(verbosity=1).run(suite)
    if not tests.wasSuccessful() or tests.testsRun!=10 or tests.skipped: raise ValueError('full_evidence_tests_required')
    from tools.analyze_successor_post_clock_sources_20261017 import analyze as source_analyze,EPOCH_PIN
    from tools.analyze_successor_post_clock_public_paths_20261017 import analyze as path_analyze
    epoch=json.loads((PACK/'capture_v1.json').read_text());sources=json.loads((PACK/'original_sources_v1.json').read_text());paths=json.loads((PACK/'public_paths_v1.json').read_text())
    source_result=source_analyze(epoch,sources)
    source_result.update(epoch_sha256=EPOCH_PIN,sources_sha256=guard.sha(PACK/'original_sources_v1.json'))
    path_result=path_analyze(epoch,sources,paths)
    path_result.update(epoch_sha256=EPOCH_PIN,sources_sha256=guard.sha(PACK/'original_sources_v1.json'),paths_sha256=guard.sha(PACK/'public_paths_v1.json'))
    if source_result!=json.loads((PACK/'source_analysis_v1.json').read_text()):raise ValueError('source_parsed_parity')
    if path_result!=json.loads((PACK/'public_path_analysis_v1.json').read_text()):raise ValueError('path_parsed_parity')
    runtime=ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json'
    if runtime.stat().st_size>4*1024**2:raise ValueError('runtime_read_bound')
    status=json.loads(runtime.read_text());now=int(time.time()*1000)
    command="import json;from pathlib import Path;p=Path('/proc/1099594/cmdline');print(json.dumps(p.read_bytes().decode().rstrip(chr(0)).split(chr(0)) if p.exists() else []))"
    args=json.loads(subprocess.check_output(['sudo','docker','exec','ix-trading-v4-manager-1','python','-c',command],text=True))
    identity=args==['python3','-m','execution_layer_v4.successor_demo_consumer_v2','--root','/srv/ai-server/trading']
    guard.guards()
    proof=dict(tests_passed=10,source_complete_parity=True,public_path_complete_parity=True,
               input_hashes={p.name:guard.sha(p) for p in PACK.glob('*.json')},observed_at_ms=now,
               consumer_state=status['state'],orders_enabled=status['orders_enabled'],
               consumer_age_ms=now-status['generated_at_ms'],consumer_started_at_ms=status['counters']['started_at_ms'],
               original_consumer_pid_identity_matches=identity,financial_pins_unchanged=True,
               pid_namespace='ix-trading-v4-manager-1',prior_host_namespace_probe_not_process_failure=True,
               exchange_requests=0,runtime_changes=0,financial_writes=0)
    with output.open('x') as stream:json.dump(proof,stream,sort_keys=True,indent=2)
    print(json.dumps(proof))


if __name__=='__main__':main()
