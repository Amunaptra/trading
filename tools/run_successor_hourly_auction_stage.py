from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
import research_lab.cpc_successor_v1
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
research_lab.cpc_successor_v1.__path__=[str(STAGE/'research_lab/cpc_successor_v1'),
                                     *research_lab.cpc_successor_v1.__path__]


def main():
    from research_lab.cpc_successor_v1 import hourly_failed_auction_v1 as source
    from tools.test_successor_hourly_failed_auction import seed,bar
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(name) for name in (
        'tools.test_successor_hourly_failed_auction','tools.test_successor_peer_direction_information',
        'tools.test_successor_price_hierarchy_owner','tools.test_successor_setup_hierarchy','tools.test_successor_setup_owner_v3'))
    run=unittest.TextTestRunner().run(suite)
    if not run.wasSuccessful() or run.testsRun!=62 or run.skipped:raise ValueError('all62_tests_required')
    witnesses=[]
    for mirror in (False,True):
        initial=seed(mirror)
        escape=source.advance(initial,bar(14,112,114,111,mirror),as_of_ms=bar(14,112,114,111,mirror)['close_time'])
        returned=source.advance(escape.state,bar(15,109,113,107,mirror),as_of_ms=bar(15,109,113,107,mirror)['close_time'])
        witnesses.append(dict(sealed_range=asdict(initial),escape=asdict(escape),returned=asdict(returned)))
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    proof=dict(test_count=run.testsRun,skips=0,synthetic_witnesses=witnesses,
        module_sha256=sha(Path(source.__file__)),
        contract_sha256=sha(STAGE/'successor_hourly_failed_auction_contract_20261013.md'),
        continuous_universe_owner_implemented=False,economic_cohort_implemented=False,
        live_source_implemented=False,runtime_authority='NONE',financial_changes=0)
    target=STAGE/'successor_hourly_auction_core_proof_20261013_v1.json'
    with target.open('x',encoding='utf-8') as out:json.dump(proof,out,sort_keys=True,indent=2)
    print(json.dumps(dict(test_count=run.testsRun,skips=0,witness_count=len(witnesses),
        source_timeframe='1h',economic_validation=False,live_source_implemented=False)))


if __name__=='__main__':main()
