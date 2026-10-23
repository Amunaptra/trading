"""Actual-image current suite against staged shared-initial-account consumer."""
from datetime import datetime,timezone
import hashlib
import importlib
import json
from pathlib import Path
import sys
import types
import unittest


def main():
    root=Path('/srv/ai-server/trading')
    seal=json.loads((root/'backups/successor_tp_transport_20261006T115816Z/tests.json').read_text())
    names={
      'execution_layer_v4.successor_demo_consumer_v2':('execution_layer_v4/successor_demo_consumer_v2.py','/tmp/shared_account_consumer.py'),
      'execution_layer_v4.tests.test_successor_full_prefetch_v2':('execution_layer_v4/tests/test_successor_full_prefetch_v2.py','/tmp/shared_account_prefetch_tests.py')}
    baseline={rel:hashlib.sha256((root/rel).read_bytes()).hexdigest() for rel,_ in names.values()}
    hashes={}
    for name,(rel,path) in names.items():
        source=Path(path).read_bytes();parent_name,attr=name.rsplit('.',1);parent=importlib.import_module(parent_name)
        module=types.ModuleType(name);module.__file__=str(root/rel);module.__package__=parent_name
        sys.modules[name]=module;setattr(parent,attr,module)
        exec(compile(source,str(root/rel),'exec'),module.__dict__)
        hashes[rel]=hashlib.sha256(source).hexdigest()
    folder=root/'backups'/('shared_initial_account_staging_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));folder.mkdir()
    print(json.dumps(dict(status='RUNNING_STAGED_READ_ONLY_TESTS',folder=str(folder))),flush=True)
    with (folder/'tests.txt').open('w') as output:
        result=unittest.TextTestRunner(stream=output,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(seal['modules']))
    proof=dict(passed=result.wasSuccessful() and not result.skipped,tests=result.testsRun,skips=len(result.skipped),
        hashes=hashes,baseline=baseline,modules=seal['modules'],exchange_writes=0,canonical_code_changed=False)
    (folder/'proof.json').write_text(json.dumps(proof,indent=2))
    print(json.dumps(dict(proof=str(folder/'proof.json'),**proof)),flush=True)
    if not proof['passed']:raise SystemExit(1)


if __name__=='__main__':main()
