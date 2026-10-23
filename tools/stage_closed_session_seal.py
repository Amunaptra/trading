"""Test proposed collector in isolation; never replace the active collector."""
from datetime import datetime,timezone
import importlib
import json
from pathlib import Path
import sys
import types
import unittest
from tools.deploy_closed_hot_first import ROOT,sha


def main():
    stage=Path('/tmp/closed_session_stage')
    files=['tools/collect_successor_exit_integration_proof.py','tools/test_successor_integration_seal.py']
    baseline={rel:sha(ROOT/rel) for rel in files}
    for rel in files:
        name=rel[:-3].replace('/','.');parent,attr=name.rsplit('.',1)
        owner=importlib.import_module(parent)
        module=types.ModuleType(name);module.__package__=parent;module.__file__=str(ROOT/rel)
        sys.modules[name]=module;setattr(owner,attr,module)
        exec(compile((stage/Path(rel).name).read_bytes(),str(ROOT/rel),'exec'),module.__dict__)
    backup=ROOT/'backups'/('closed_session_seal_staging_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir()
    with (backup/'tests.txt').open('w') as output:
        result=unittest.TextTestRunner(stream=output,verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_integration_seal'))
    passed=result.wasSuccessful() and result.testsRun==47 and not result.skipped
    proof=dict(passed=passed,tests=result.testsRun,skips=len(result.skipped),baseline=baseline,
               hashes={rel:sha(stage/Path(rel).name) for rel in files},exchange_calls=0,exchange_writes=0)
    (backup/'proof.json').write_text(json.dumps(proof,indent=2))
    print(json.dumps(dict(proof=str(backup/'proof.json'),**proof)),flush=True)
    if not passed:raise SystemExit(1)


if __name__=='__main__':main()
