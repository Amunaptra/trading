"""Additive source-proof reader support; no financial/source runtime mutation."""
import argparse
from datetime import datetime, timezone
import importlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import types
import unittest
from tools.deploy_closed_hot_first import ROOT, sha, sync_lock

STAGE=Path('/tmp/successor_public_shards_stage')
FILES=('tools/collect_successor_exit_integration_proof.py','tools/test_successor_integration_seal.py')


def replace(source,target):
    pending=target.with_suffix('.source-seal-pending')
    shutil.copy2(source,pending)
    pending.chmod(target.stat().st_mode&0o777)
    pending.replace(target)


def tests(path):
    with path.open('w') as output:
        result=unittest.TextTestRunner(stream=output,verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_integration_seal'))
    if not result.wasSuccessful() or result.testsRun!=49 or result.skipped:
        raise ValueError('exact_49_source_seal_tests_required')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=('stage','install','rollback'))
    parser.add_argument('--proof',type=Path)
    parser.add_argument('--backup',type=Path)
    options=parser.parse_args()
    if options.mode=='stage':
        before={rel:sha(ROOT/rel) for rel in FILES}
        for rel in FILES:
            name=rel[:-3].replace('/','.');parent,attr=name.rsplit('.',1)
            owner=importlib.import_module(parent);module=types.ModuleType(name)
            module.__package__=parent;module.__file__=str(ROOT/rel)
            sys.modules[name]=module;setattr(owner,attr,module)
            exec(compile((STAGE/Path(rel).name).read_bytes(),module.__file__,'exec'),module.__dict__)
        backup=ROOT/'backups'/('successor_public_shards_seal_staging_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir();tests(backup/'tests.txt')
        proof=dict(passed=True,tests=49,skips=0,baseline=before,
            hashes={rel:sha(STAGE/Path(rel).name) for rel in FILES},exchange_writes=0)
        (backup/'proof.json').write_text(json.dumps(proof,indent=2))
        print(json.dumps(dict(proof=str(backup/'proof.json'),**proof)),flush=True)
        return
    evidence=options.backup/'proof.json' if options.mode=='rollback' else options.proof
    if evidence is None or evidence.resolve().parent.parent!=ROOT/'backups':
        raise ValueError('exact_source_seal_proof_required')
    proof=json.loads(evidence.read_text())
    if proof.get('passed') is not True or proof.get('tests')!=49 or proof.get('skips')!=0:
        raise ValueError('exact_49_source_seal_proof_required')
    with sync_lock():
        if options.mode=='rollback':
            for rel in FILES:
                if sha(ROOT/rel)!=proof['installed_hashes'][rel] or sha(options.backup/rel)!=proof['original_hashes'][rel]:
                    raise ValueError('source_seal_rollback_drift')
            for rel in FILES:replace(options.backup/rel,ROOT/rel)
            print('Read-only proof collector rolled back; financial history unchanged.')
            return
        if set(proof.get('baseline',{}))!=set(FILES) or set(proof.get('hashes',{}))!=set(FILES):
            raise ValueError('exact_source_seal_files_required')
        for rel in FILES:
            if sha(ROOT/rel)!=proof['baseline'][rel] or sha(STAGE/Path(rel).name)!=proof['hashes'][rel]:
                raise ValueError('source_seal_concurrent_drift')
        backup=ROOT/'backups'/('successor_public_shards_tools_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir()
        for rel in FILES:
            saved=backup/rel;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/rel,saved)
        try:
            for rel in FILES:replace(STAGE/Path(rel).name,ROOT/rel)
            tests(backup/'tests.txt')
            result=subprocess.run([sys.executable,'-m','tools.collect_successor_exit_integration_proof'],
                cwd=ROOT,capture_output=True,text=True,check=True,timeout=40)
        except BaseException:
            for rel in FILES:replace(backup/rel,ROOT/rel)
            raise
        (backup/'proof.json').write_text(json.dumps(dict(passed=True,tests=49,skips=0,
            original_hashes=proof['baseline'],installed_hashes=proof['hashes'],
            pre_runtime_integration=result.stdout.strip(),exchange_writes=0,restarts=0),indent=2))
        shutil.copy2(options.proof,backup/'staging-proof.json')
    print(json.dumps(dict(backup=str(backup),tests=49,passed=True)),flush=True)


if __name__=='__main__':main()
