"""Extend engineering probe ancestry only; no orders, policy or runtime edits."""
from datetime import datetime,timezone
import importlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import types
import unittest
from tools.deploy_closed_hot_first import ROOT,sha


def main():
    stage=Path('/tmp/successor_dns_stage')
    files=['tools/test_successor_parallel_demo.py','tools/test_successor_parallel_demo_safety.py']
    modules=['tools.test_successor_parallel_demo_safety','tools.test_analyze_successor_parallel_demo_result']
    baseline={rel:sha(ROOT/rel) for rel in files};hashes={rel:sha(stage/Path(rel).name) for rel in files}
    backup=ROOT/'backups'/('successor_dns_probe_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir()
    for rel in files:
        name=rel[:-3].replace('/','.');parent,attr=name.rsplit('.',1)
        owner=importlib.import_module(parent);module=types.ModuleType(name)
        module.__package__=parent;module.__file__=str(ROOT/rel)
        sys.modules[name]=module;setattr(owner,attr,module)
        exec(compile((stage/Path(rel).name).read_bytes(),module.__file__,'exec'),module.__dict__)
    with (backup/'stage-tests.txt').open('w') as output:
        result=unittest.TextTestRunner(stream=output,verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromNames(modules))
    if not result.wasSuccessful() or result.testsRun!=37 or result.skipped:
        raise ValueError('exact37_probe_safety_required')
    for rel in files:
        if sha(ROOT/rel)!=baseline[rel] or sha(stage/Path(rel).name)!=hashes[rel]:
            raise ValueError('probe_stage_or_preimage_drift')
        saved=backup/rel;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/rel,saved)
    try:
        for rel in files:
            pending=(ROOT/rel).with_suffix('.dns-probe-pending')
            shutil.copy2(stage/Path(rel).name,pending);pending.chmod((ROOT/rel).stat().st_mode&0o777)
            pending.replace(ROOT/rel)
        installed=subprocess.run([sys.executable,'-m','unittest',*modules],cwd=ROOT,
                                 capture_output=True,text=True,timeout=40)
        (backup/'installed-tests.txt').write_text(installed.stdout+installed.stderr)
        if installed.returncode or 'Ran 37 tests' not in installed.stderr or 'skipped=' in installed.stderr:
            raise ValueError('installed37_probe_safety_failed')
    except BaseException:
        for rel in files:shutil.copy2(backup/rel,ROOT/rel)
        raise
    proof=dict(passed=True,tests=37,skips=0,original_hashes=baseline,installed_hashes=hashes,
               exchange_calls=0,exchange_writes=0,policy_changed=False,runtime_sources_changed=False)
    (backup/'proof.json').write_text(json.dumps(proof,indent=2))
    print(json.dumps(dict(backup=str(backup),**proof)),flush=True)


if __name__=='__main__':main()
