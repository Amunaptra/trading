"""Deploy versioned close publication timing, code-only rollback."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT=Path('/srv/ai-server/trading')
BASELINES={
 'execution_layer_v4/sync_closed_trades_once.py':'d6a3b41596b5e71e046376c8e2e357666fc9e19c0cedd5b1b9718d82b026c927',
 'execution_layer_v4/materialize_closed_trades_duckdb.py':'9756bff1cc2e0e4df7eb3538de16ebe6b001512f87d44f564770ff7bf4fe16f1',
 'execution_layer_v4/ui/app.py':'c428a183f8e5bc70a9b5a44d9940ac4f4f8d79d4b872e1b466eca32ad1d05b85',
}
TESTS=('test_successor_close_publish_priority','test_ui_closed_source_scope','test_materialize_closed_trades_duckdb')


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    from tools.repair_successor_velvet_incident import maintenance_lock
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=('install','rollback'))
    parser.add_argument('--backup',type=Path);args=parser.parse_args()
    if args.mode=='rollback':
        b=args.backup
        if b is None or b.resolve().parent!=ROOT/'backups':raise ValueError('exact_backup_required')
        proof=json.loads((b/'proof.json').read_text())
        with maintenance_lock():
            for rel,h in proof['installed_hashes'].items():
                if sha(ROOT/rel)!=h or sha(b/rel)!=proof['original_hashes'][rel]:raise ValueError('rollback_drift')
            for rel in proof['installed_hashes']:
                pending=(ROOT/rel).with_suffix('.rollback');shutil.copy2(b/rel,pending);pending.replace(ROOT/rel)
        print('Code restored; reload only V4 UI workers. No ledger/DB restore.');return
    stage=Path('/tmp/close_timing_stage')
    files=list(BASELINES)+['execution_layer_v4/tests/'+t+'.py' for t in TESTS]
    for rel,h in BASELINES.items():
        if sha(ROOT/rel)!=h:raise ValueError('live_preimage_drift:'+rel)
    staged_hashes={rel:sha(stage/Path(rel).name) for rel in files}
    for rel in files:compile((stage/Path(rel).name).read_bytes(),rel,'exec')
    policies={p:sha(ROOT/p) for p in ['execution_layer_v4/config/settings.json','execution_layer_v4/config/successor_demo_activation_v2.json']}
    with maintenance_lock():
        for rel,h in BASELINES.items():
            if sha(ROOT/rel)!=h:raise ValueError('locked_preimage_drift')
        b=ROOT/'backups'/('close_publication_timing_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));b.mkdir()
        original={rel:sha(ROOT/rel) for rel in files}
        for rel in files:
            saved=b/rel;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/rel,saved)
            source=stage/Path(rel).name
            if sha(source)!=staged_hashes[rel]:raise ValueError('stage_drift')
            pending=(ROOT/rel).with_suffix('.timing-pending');shutil.copy2(source,pending);pending.replace(ROOT/rel)
        result=subprocess.run(['python','-m','unittest']+['execution_layer_v4.tests.'+t for t in TESTS],cwd=ROOT,capture_output=True,text=True)
        (b/'tests.txt').write_text(result.stdout+result.stderr)
        passed=result.returncode==0 and 'Ran 18 tests' in result.stderr and 'skipped=' not in result.stderr
        if not passed:
            for rel in files:shutil.copy2(b/rel,ROOT/rel)
            raise ValueError('installed_tests_failed_code_restored')
        if any(sha(ROOT/p)!=h for p,h in policies.items()):raise ValueError('policy_drift')
        proof=dict(passed=True,tests=18,skips=0,original_hashes=original,installed_hashes={rel:sha(ROOT/rel) for rel in files},
                   policies=policies,exchange_writes=0,history_rewritten=False,ui_worker_reload_required=True)
        (b/'proof.json').write_text(json.dumps(proof,indent=2))
    print(json.dumps(dict(backup=str(b),**proof)))


if __name__=='__main__':main()
