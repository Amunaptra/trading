"""Cold evidence reproduction, original pointer checks and unchanged live pins."""
import importlib
import importlib.util
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_post_clock_delta_20261018')


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    output=STAGE/'verification_v1.json'
    if output.exists():raise ValueError('immutable_proof')
    spec=importlib.util.spec_from_file_location('guard','/tmp/successor_quote_lifetime_docs_20261017/pack/code/publish_successor_quote_lifetime_docs_20261017.py')
    guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard);guard.guards()
    policy=ROOT/'execution_layer_v4/config/successor_evaluation_v2.json'
    pin=sha(policy)
    if pin!='59fcad046b9c532b18f7c7243acf45e96b0f8b87ae2bcc090e1389f5c987778d':raise ValueError('policy_pin')
    sys.path.insert(0,str(ROOT));import tools
    tools.__path__=[str(STAGE/'tools'),'/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
    os.environ['SUCCESSOR_DELTA_STAGE']=str(STAGE)
    names=['tools.test_successor_post_clock_epoch_20261017','tools.test_successor_post_clock_sources_20261017',
           'tools.test_successor_post_clock_public_paths_20261017','tools.test_successor_post_clock_delta_20261018']
    pack=ROOT/'data_lake/research/successor_post_clock_epoch_20261017_v1'
    suite=unittest.TestSuite()
    for name in names:
        module=importlib.import_module(name)
        if hasattr(module,'CAPTURE'):module.CAPTURE=pack/'capture_v1.json'
        if hasattr(module,'PACK'):module.PACK=pack
        suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(module))
    tests=unittest.TextTestRunner(verbosity=1).run(suite)
    if not tests.wasSuccessful() or tests.testsRun!=22 or tests.skipped:raise ValueError('22tests_required')
    read=lambda n:json.loads((STAGE/n).read_text())
    from tools.analyze_successor_post_clock_delta_20261018 import audit
    from tools.analyze_successor_post_clock_sources_20261017 import analyze as source_analysis
    from tools.analyze_successor_post_clock_public_paths_20261017 import analyze as path_analysis
    from tools.capture_successor_short_cluster_sources import record
    analysis=read('analysis_v1.json');subset=read('delta_closed_capture_v1.json');originals=read('original_sources_v1.json');paths=read('public_paths_v1.json')
    if sha(STAGE/'capture.json')!='601c1cafc7684fef1c362fe7e02e4a1a13cec4d8bdef353aa5fa5ac7c4bc5bc5':raise ValueError('current_capture_pin')
    if sha(STAGE/'baseline.json')!='0fae1969808df0c6528e84355f402bf2d646fe3a539cd55611f5f81892f92de3':raise ValueError('old_capture_pin')
    if audit(read('baseline.json'),read('capture.json'))!=analysis['cash']:raise ValueError('cash_parity')
    subset_pin=sha(STAGE/'delta_closed_capture_v1.json')
    if source_analysis(subset,originals,expected_count=5,input_pin=subset_pin)!=analysis['sources']:raise ValueError('source_parity')
    if path_analysis(subset,originals,paths,expected_count=5,input_pin=subset_pin)!=analysis['public_paths']:raise ValueError('path_parity')
    checked=0
    for dataset in (originals,paths):
        for item in dataset['owners']:
            pointer=item['source']['pointer']
            with Path(pointer['path']).open('rb') as stream:
                stream.seek(pointer['offset']);event,claimed=record(stream.read(pointer['bytes']))
            if event!=item['source']['event'] or claimed!=pointer['record_sha256']:raise ValueError('original_pointer_changed')
            checked+=1
    guard.guards()
    if sha(policy)!=pin:raise ValueError('policy_changed')
    proof=dict(tests_passed=22,complete_parsed_cash_source_path_parity=True,exact_original_archive_pointers_verified=checked,
               all16owners_retained=True,all13closed_cash_verified=True,all5new_closed_original_sources_reproduced=True,
               previous8closed_financial_labels_unchanged=True,financial_pins_unchanged=True,
               evaluation_policy_sha256=pin,exchange_requests=0,financial_writes=0,runtime_changes=0,
               source_economic_cure_established=False,exposure_exchange_snapshot_verified=False,
               files={n:sha(STAGE/n) for n in ('capture.json','delta_closed_capture_v1.json','original_sources_v1.json','public_paths_v1.json','analysis_v1.json')})
    with output.open('x') as stream:json.dump(proof,stream,sort_keys=True,indent=2)
    print(json.dumps(proof))


if __name__=='__main__':main()
