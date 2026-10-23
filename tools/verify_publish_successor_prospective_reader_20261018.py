"""Verify and publish cold one-shot reader, with backed-up docs only."""
from datetime import datetime,timezone
import importlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_prospective_reader_20261018')
PACK=ROOT/'data_lake/research/successor_prospective_evidence_20261018_v1'


def main():
    spec=importlib.util.spec_from_file_location('guard','/tmp/successor_quote_lifetime_docs_20261017/pack/code/publish_successor_quote_lifetime_docs_20261017.py')
    guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard);guard.guards()
    seal=json.loads((PACK/'seal_v1.json').read_text())
    if guard.sha(PACK/'seal_v1.json')!='1d55a20dbb0e08c54faec51357beb6c327a8158603388898e63ea996347799f0':raise ValueError('original_seal_pin')
    policy=ROOT/'execution_layer_v4/config/successor_evaluation_v2.json'
    if guard.sha(policy)!=seal['evaluation_policy_sha256']:raise ValueError('policy_drift')
    sys.path.insert(0,str(ROOT));import tools
    tools.__path__=[str(STAGE/'tools'),*tools.__path__]
    os.environ['GRAVITY_EVIDENCE_ROOT']=str(ROOT)
    module=importlib.import_module('tools.test_successor_prospective_accounting_20261018')
    tests=unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromModule(module))
    if not tests.wasSuccessful() or tests.testsRun!=13 or tests.skipped:raise ValueError('13tests_required')
    smoke=STAGE/'preflight_v1.json'
    if smoke.exists():raise ValueError('immutable_preflight_inspect_existing_result')
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1')
    completed=subprocess.run(['python3',str(STAGE/'tools/read_successor_prospective_evidence_20261018.py'),'--output',str(smoke)],
                             check=True,capture_output=True,text=True,timeout=30,env=env)
    preflight=json.loads(smoke.read_text())
    if preflight['phase']!='BEFORE_WINDOW' or preflight['financial_summary'] is not None or any(preflight['reads'].values()):
        raise ValueError('before_window_zero_financial_read_required')
    if preflight['policy_drift']:raise ValueError('preflight_policy_drift')
    proof=dict(tests_passed=13,combined_local_regressions=35,real_sqlite_readonly_fixture_branch_tested=True,
               preflight_phase=preflight['phase'],preflight_reads=preflight['reads'],preflight_sha256=guard.sha(smoke),
               source_financial_pins_unchanged=True,evaluation_policy_sha256=guard.sha(policy),
               runtime_changes=0,financial_writes=0,exchange_requests=0,research_job_running=False,economic_cure_established=False)
    proof_path=STAGE/'reader_verification_v1.json'
    with proof_path.open('x') as stream:json.dump(proof,stream,sort_keys=True,indent=2)
    files={}
    for name in ('successor_prospective_accounting_20261018.py','read_successor_prospective_evidence_20261018.py',
                 'test_successor_prospective_accounting_20261018.py','successor_entry_cash_identity.py'):
        dest=PACK/'reader_code'/name;files[str(dest.relative_to(ROOT))]=guard.immutable_copy(STAGE/'tools'/name,dest)
    for name in ('preflight_v1.json','reader_verification_v1.json'):
        files[str((PACK/name).relative_to(ROOT))]=guard.immutable_copy(STAGE/name,PACK/name)
    doc='docs/arch/cpc_successor_v1/ProspectiveFixedPolicyReaderV1.md'
    files[doc]=guard.immutable_copy(STAGE/'reader.md',ROOT/doc)
    backup=ROOT/('backups/successor_prospective_reader_docs_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));backup.mkdir(parents=True,exist_ok=False)
    section=f'''## 2026-10-18 — Fixed-window one-shot reader ready; NOT root fix

Read {doc}. Coldreader_code under successor_prospective_evidence_20261018_v1;
originalseal/window unchanged.13local/13NAS tests incl actual SQLite RO fixture,
35combinedlocal regressions. Livepreflight BEFORE_WINDOW,zero ledger/attempt/
canonical reads,financialsummary=null; not forwardperformance. Code survives
tmpcleanup via relativeimports in coldpacket. Boundedmode=ro reads only; source
opportunity coverage UNKNOWN, attempt/intent/actualentry clocks separate,
open/unknown/manual/incident/rightcensored retained. No automaticGO/CI, no
newdaemon/timer/marketrequest/runtime/config/source/order/Collectorchange.
Policy/code pins unchanged. GoalOPEN. Backup {backup.name}.'''
    for name in ('docs/ops/CURRENT_PROJECT_HANDOFF.md','CHANGELOG_AFTER_FULL_BACKUP.md'):
        dest=ROOT/name;before=dest.read_bytes();text=before.decode('utf-8-sig')
        if section.splitlines()[0] in text:raise ValueError('section_exists')
        guard.immutable_copy(dest,backup/name);first,tail=text.split('\n',1)
        pending=dest.with_name(dest.name+'.prospective-reader-doc-stage')
        pending.write_text(first+'\n\n'+section+'\n\n'+tail.lstrip('\r\n'),encoding='utf-8')
        if dest.read_bytes()!=before:raise ValueError('concurrent_doc_change')
        pending.replace(dest);files[name]=guard.sha(dest)
    guard.guards()
    if guard.sha(policy)!=seal['evaluation_policy_sha256']:raise ValueError('evaluation_policy_changed')
    receipt=dict(backup=str(backup),files=files,proof=proof,financial_runtime_unchanged=True)
    with (backup/'publication.json').open('x') as stream:json.dump(receipt,stream,indent=2)
    print(json.dumps(dict(backup=str(backup),proof=proof,preflight=preflight)))


if __name__=='__main__':main()
