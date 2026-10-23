"""Cold NAS replay only; never re-run the acquisition collectors."""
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
STAGE=Path('/tmp/successor_public_mark_basis_20261017')
PACK=STAGE/'data_lake/research/successor_post_clock_epoch_20261017_v1'
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]


def main():
    output=STAGE/'replay_proof_v1.json'
    if output.exists():raise ValueError('immutable_proof_no_rerun')
    spec=importlib.util.spec_from_file_location('guard','/tmp/successor_quote_lifetime_docs_20261017/pack/code/publish_successor_quote_lifetime_docs_20261017.py')
    guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard);guard.guards()
    PACK.mkdir(parents=True,exist_ok=True)
    for name in ('capture_v1.json','source_analysis_v1.json','public_path_analysis_v1.json'):
        source=ROOT/'data_lake/research/successor_post_clock_epoch_20261017_v1'/name;dest=PACK/name
        if dest.exists() and guard.sha(dest)!=guard.sha(source):raise ValueError('fixture_conflict')
        if not dest.exists():shutil.copy2(source,dest)
    source=STAGE/'a_demo_mark_transport_v2.json';dest=PACK/source.name
    if dest.exists() and guard.sha(dest)!=guard.sha(source):raise ValueError('demo_fixture_conflict')
    if not dest.exists():shutil.copy2(source,dest)
    suite=unittest.defaultTestLoader.loadTestsFromNames(['tools.test_successor_post_clock_public_mark_20261017','tools.test_successor_a_mark_discrepancy_20261017'])
    tests=unittest.TextTestRunner(verbosity=1).run(suite)
    if not tests.wasSuccessful() or tests.testsRun!=11 or tests.skipped:raise ValueError('11_cold_tests_required')
    from tools.analyze_successor_post_clock_public_mark_20261017 import analyze as public_analyze
    from tools.analyze_successor_a_mark_discrepancy_20261017 import analyze as demo_analyze
    def read(name):return json.loads((PACK/name).read_text())
    epoch=read('capture_v1.json');public=read('public_mark_observations_v1.json')
    calculated=public_analyze(epoch,public,read('source_analysis_v1.json'),read('public_path_analysis_v1.json'))
    expected=read('public_mark_analysis_v1.json');pins=expected.pop('input_sha256')
    if calculated!=expected:raise ValueError('public_full_parsed_parity')
    for key,name in (('epoch','capture_v1.json'),('observations','public_mark_observations_v1.json'),
                     ('source_analysis','source_analysis_v1.json'),('last_paths','public_path_analysis_v1.json')):
        if guard.sha(PACK/name)!=pins[key]:raise ValueError('public_input_pin')
    calculated=demo_analyze(epoch,public,read('a_demo_mark_transport_v2.json'))
    expected=read('a_mark_discrepancy_analysis_v2.json');pins=expected.pop('input_sha256')
    if calculated!=expected:raise ValueError('A_full_parsed_parity')
    for key,name in (('epoch','capture_v1.json'),('public','public_mark_observations_v1.json'),('demo','a_demo_mark_transport_v2.json')):
        if guard.sha(PACK/name)!=pins[key]:raise ValueError('A_input_pin')
    if public['protocol_sha256']!=guard.sha(STAGE/'docs/arch/cpc_successor_v1/PostClockPublicMarkBasisDiagnosticV1.md'):
        raise ValueError('precommitted_public_protocol')
    status=json.loads((ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text());now=int(time.time()*1000)
    command="import json;from pathlib import Path;p=Path('/proc/1099594/cmdline');print(json.dumps(p.read_bytes().decode().rstrip(chr(0)).split(chr(0)) if p.exists() else []))"
    args=json.loads(subprocess.check_output(['sudo','docker','exec','ix-trading-v4-manager-1','python','-c',command],text=True))
    identity=args==['python3','-m','execution_layer_v4.successor_demo_consumer_v2','--root','/srv/ai-server/trading']
    guard.guards()
    proof=dict(tests_passed=11,public_full_parsed_parity=True,A_full_parsed_parity=True,
               original_consumer_pid_identity_matches=identity,pid_namespace='ix-trading-v4-manager-1',
               consumer_started_at_ms=status['counters']['started_at_ms'],consumer_age_ms=now-status['generated_at_ms'],
               consumer_state=status['state'],orders_enabled=status['orders_enabled'],financial_pins_unchanged=True,
               verification_exchange_requests=0,financial_writes=0,runtime_changes=0,
               artifacts_sha256={p.name:guard.sha(p) for p in PACK.glob('*.json')})
    with output.open('x') as stream:json.dump(proof,stream,sort_keys=True,indent=2)
    print(json.dumps(proof))


if __name__=='__main__':main()
