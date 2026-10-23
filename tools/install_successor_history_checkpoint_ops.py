"""Test staged deployment helpers on Linux before making rollback tools durable."""
from datetime import datetime, timezone
import hashlib
import importlib
import json
from pathlib import Path
import shutil
import sys
import types
import unittest

ROOT=Path('/srv/ai-server/trading')
STAGE=Path('/tmp/successor_history_checkpoint_stage')
FILES=('tools/stage_successor_history_checkpoint.py',
       'tools/manage_successor_history_checkpoint_seal.py',
       'tools/deploy_successor_history_checkpoint.py',
       'tools/test_successor_history_checkpoint_ops.py',
       'tools/install_successor_history_checkpoint_ops.py')


def main():
    if any((ROOT/rel).exists() for rel in FILES):
        raise ValueError('checkpoint_ops_must_be_new_exact_files')
    hashes={rel:hashlib.sha256((STAGE/Path(rel).name).read_bytes()).hexdigest() for rel in FILES}
    backup=ROOT/'backups'/('successor_history_checkpoint_ops_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir()
    for rel in (FILES[2],FILES[3]):
        name=rel[:-3].replace('/','.');parent,attr=name.rsplit('.',1)
        owner=importlib.import_module(parent);module=types.ModuleType(name)
        module.__package__=parent;module.__file__=str(ROOT/rel)
        sys.modules[name]=module;setattr(owner,attr,module)
        exec(compile((STAGE/Path(rel).name).read_bytes(),module.__file__,'exec'),module.__dict__)
    with (backup/'tests.txt').open('w') as output:
        result=unittest.TextTestRunner(stream=output,verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_history_checkpoint_ops'))
    if not result.wasSuccessful() or result.testsRun!=8 or result.skipped:
        raise ValueError('exact_8_checkpoint_ops_tests_required')
    installed=[]
    try:
        for rel in FILES:
            source=STAGE/Path(rel).name
            if hashlib.sha256(source.read_bytes()).hexdigest()!=hashes[rel]:
                raise ValueError('checkpoint_ops_staging_drift')
            saved=backup/rel;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,saved)
            target=ROOT/rel
            if target.exists():raise ValueError('checkpoint_ops_concurrent_creation')
            pending=target.with_suffix('.checkpoint-ops-pending')
            shutil.copy2(source,pending);pending.chmod(0o644);pending.replace(target)
            installed.append(rel)
    except BaseException:
        for rel in installed:
            inactive=backup/'inactive'/rel;inactive.parent.mkdir(parents=True,exist_ok=True)
            (ROOT/rel).rename(inactive)
        raise
    (backup/'proof.json').write_text(json.dumps(dict(passed=True,tests=8,skips=0,
        new_files=hashes,financial_history_untouched=True,exchange_writes=0,restarts=0),indent=2))
    print(json.dumps(dict(backup=str(backup),tests=8,passed=True)))


if __name__=='__main__':main()
