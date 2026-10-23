"""Image-test and hash-checked install of legacy writer ownership repair."""
import hashlib
import importlib
import json
import os
from pathlib import Path
import shutil
import signal
import sys
import unittest
from datetime import datetime,timezone

ROOT=Path('/srv/ai-server/trading')
STAGE=Path('/tmp/successor_management_hold_20261019')
SOURCES=[('successor_management_hold_v1','execution_layer_v4/src/successor_management_hold_v1.py'),
 ('execution_layer_v4.protect_position_once','execution_layer_v4/protect_position_once.py'),
 ('execution_layer_v4.profit_lock_mirror_once','execution_layer_v4/profit_lock_mirror_once.py')]
TESTS=['test_successor_management_hold_v1','test_successor_stop_moves_v2',
 'test_protection_duplicate_ack','test_profit_lock_read_preparation','test_profit_lock_fee_profile',
 'test_profit_lock_mirror_tp2_fail_open','test_unicode_protection_client_ids']
CONFIG=['execution_layer_v4/config/settings.json','execution_layer_v4/config/successor_demo_activation_v2.json']


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def main():
    sys.path.insert(0,str(ROOT));sys.dont_write_bytecode=True
    if '--install' in sys.argv:
        assert os.readlink('/proc/self/ns/mnt')=='mnt:[4026532620]'
        from tools.repair_successor_velvet_incident import maintenance_lock
        proof=json.loads((STAGE/'tests.json').read_text())
        assert proof['passed'] and not proof['skips'] and proof['production_unchanged']
        with maintenance_lock():
            for rel,value in proof['before'].items():assert sha(ROOT/rel)==value,'preimage_changed:'+rel
            backup=ROOT/'backups'/('successor_management_hold_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
            backup.mkdir()
            for rel,value in proof['before'].items():
                if value:
                    out=backup/rel;out.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/rel,out)
            shutil.copy2(STAGE/'tests.json',backup/'image_tests.json')
            receipt=dict(backup=str(backup),before_hashes=proof['before'],installed_hashes={},
                strategy_policy_changed=False,financial_execution_repair=True,consumer_restarted=False,
                installed=False,ledger_modified=False)
            for name,rel in SOURCES:
                source=STAGE/Path(rel).name;assert sha(source)==proof['staged_hashes'][rel]
                compile(source.read_bytes(),str(ROOT/rel),'exec')
                target=ROOT/rel;pending=target.with_name(target.name+'.ownership-stage')
                shutil.copy2(source,pending);os.chmod(pending,0o644);pending.replace(target)
                receipt['installed_hashes'][rel]=sha(target)
            # Already-imported one-shot workers must not run old code after lock release.
            killed=[]
            for proc in Path('/proc').iterdir():
                if not proc.name.isdigit():continue
                try:parts=(proc/'cmdline').read_bytes().decode().rstrip('\0').split('\0')
                except (OSError,UnicodeError):continue
                if parts in (['python3','profit_lock_mirror_once.py','--read-outside-write-lock'],
                              ['python3','protect_position_once.py']):
                    os.kill(int(proc.name),signal.SIGTERM);killed.append(int(proc.name))
            receipt.update(installed=True,old_oneshot_workers_terminated=killed)
            assert all(sha(ROOT/rel)==proof['before'][rel] for rel in CONFIG)
            (backup/'deployment.json').write_text(json.dumps(receipt,indent=2,sort_keys=True))
        print(json.dumps(receipt));return
    before={rel:sha(ROOT/rel) for _,rel in SOURCES}
    before.update({rel:sha(ROOT/rel) for rel in CONFIG})
    additions={
        'execution_layer_v4/protect_position_once.py':
            "    from successor_management_hold_v1 import management_hold\n    hold=management_hold(settings,matched,ROOT/'runtime')\n    if hold is not None:\n        return dict(ok=False,submitted=False,management_hold=hold,reason=hold['reason'])\n",
        'execution_layer_v4/profit_lock_mirror_once.py':
            "        from successor_management_hold_v1 import management_hold\n        hold=management_hold(settings,row,ROOT/'runtime')\n        if hold is not None:\n            updates.append(dict(event_type='profit_lock.management_held',symbol=symbol,\n                ok=False,applied=False,management_hold=hold,reason=hold['reason']))\n            continue\n"}
    for relative,addition in additions.items():
        candidate=(STAGE/Path(relative).name).read_text()
        assert candidate.count(addition)==1 and candidate.replace(addition,'')==(ROOT/relative).read_text(), 'unreviewed_source_difference:'+relative
    hashes={}
    def deny(event,args):
        if event in ('socket.connect','socket.getaddrinfo'):raise RuntimeError('test_network_denied')
        if event=='open':
            name,mode,flags=args
            if isinstance(name,(str,bytes)) and Path(name).resolve().is_relative_to(ROOT) and ((flags or 0)&3 or (flags or 0)&512):
                raise RuntimeError('production_writes_denied')
    sys.addaudithook(deny)
    files=SOURCES+[('execution_layer_v4.tests.'+name,'execution_layer_v4/tests/'+name+'.py') for name in TESTS]
    for name,relative in files:
        if name=='execution_layer_v4.tests.test_protection_duplicate_ack':
            # Its retired test-only loader is absent from the image. Bind its
            # MODULE fixture to the exact staged module, not old live bytes.
            fixture=type(sys)('execution_layer_v4.tests.test_cpc_single_target_protection')
            fixture.MODULE=sys.modules['execution_layer_v4.protect_position_once']
            sys.modules[fixture.__name__]=fixture
        if '.' in name:
            parent,attribute=name.rsplit('.',1);package=importlib.import_module(parent)
        raw=(STAGE/Path(relative).name).read_bytes()
        module=type(sys)(name);module.__file__=str(ROOT/relative);module.__package__=name.rpartition('.')[0]
        sys.modules[name]=module
        if '.' in name:setattr(package,attribute,module)
        exec(compile(raw,str(ROOT/relative),'exec'),module.__dict__)
        hashes[relative]=hashlib.sha256(raw).hexdigest()
    suite=unittest.defaultTestLoader.loadTestsFromNames(['execution_layer_v4.tests.'+t for t in TESTS])
    with (STAGE/'tests.txt').open('w') as output:result=unittest.TextTestRunner(stream=output,verbosity=2).run(suite)
    proof=dict(passed=result.wasSuccessful() and not result.skipped,tests=result.testsRun,
        skips=len(result.skipped),errors=len(result.errors),failures=len(result.failures),before=before,
        staged_hashes=hashes,production_unchanged=all(sha(ROOT/r)==v for r,v in before.items()),
        network_denied=True,production_writes_denied=True)
    (STAGE/'tests.json').write_text(json.dumps(proof,indent=2,sort_keys=True));print(json.dumps(proof))
    if not proof['passed']:raise SystemExit(1)


if __name__=='__main__':main()
