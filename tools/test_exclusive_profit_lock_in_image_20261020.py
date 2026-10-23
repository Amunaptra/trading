"""Actual image, staged manager/config only; no network or production writes."""
import hashlib,importlib,io,json,sys,unittest
from pathlib import Path
ROOT=Path('/srv/ai-server/trading');STAGE=Path('/tmp/exclusive_profit_lock_20261020')
sys.path[:0]=[str(ROOT),str(ROOT/'execution_layer_v4'),str(ROOT/'execution_layer_v4/src')]
sys.dont_write_bytecode=True
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def deny(event,args):
    if event in ('socket.connect','socket.getaddrinfo'):raise RuntimeError('network_denied')
    if event=='open':
        name,mode,flags=args
        if isinstance(name,(str,bytes)) and Path(name).resolve().is_relative_to(ROOT) and ((flags or 0)&3 or (flags or 0)&512):
            raise RuntimeError('production_writes_denied')
def main():
    paths=['execution_layer_v4/profit_lock_mirror_once.py','execution_layer_v4/config/settings.json']
    before={p:sha(ROOT/p) for p in paths}
    old=json.loads((ROOT/paths[1]).read_text());new=json.loads((STAGE/'settings.json').read_text())
    reduced=json.loads(json.dumps(new));del reduced['profit_lock_mirror']['exclusive_staged_r']
    assert reduced==old,'unrelated_settings_drift'
    sys.addaudithook(deny)
    name='execution_layer_v4.profit_lock_mirror_once';package=importlib.import_module('execution_layer_v4')
    m=type(sys)(name);m.__file__=str(ROOT/paths[0]);m.__package__=package.__name__
    sys.modules[name]=m;package.profit_lock_mirror_once=m
    source=(STAGE/'profit_lock_mirror_once.py').read_bytes()
    exec(compile(source,m.__file__,'exec'),m.__dict__)
    tests=['test_successor_exclusive_profit_lock_20261020','test_profit_lock_fee_profile',
        'test_successor_management_hold_v1','test_successor_management_steps_v2','test_successor_stop_moves_v2',
        'test_successor_exit_race_v2','test_emergency_rejection_evidence_20261019']
    for short in tests:
        name='execution_layer_v4.tests.'+short
        path=STAGE/(short+'.py')
        if path.exists():
            package=importlib.import_module('execution_layer_v4.tests');test=type(sys)(name)
            test.__file__=str(ROOT/'execution_layer_v4/tests'/(short+'.py'));test.__package__=package.__name__
            sys.modules[name]=test;setattr(package,short,test)
            exec(compile(path.read_bytes(),test.__file__,'exec'),test.__dict__)
        else:test=importlib.import_module(name)
        if short=='test_successor_exclusive_profit_lock_20261020':test.SETTINGS_PATH=STAGE/'settings.json'
    stream=io.StringIO();suite=unittest.defaultTestLoader.loadTestsFromNames(['execution_layer_v4.tests.'+n for n in tests])
    result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
    proof=dict(passed=result.wasSuccessful() and not result.skipped,tests=result.testsRun,skips=len(result.skipped),
        errors=len(result.errors),failures=len(result.failures),network_denied=True,production_writes_denied=True,
        production_unchanged=all(sha(ROOT/p)==h for p,h in before.items()),before=before,
        staged={p:sha(STAGE/Path(p).name) for p in paths})
    (STAGE/'tests.txt').write_text(stream.getvalue());(STAGE/'tests.json').write_text(json.dumps(proof,indent=2))
    print(stream.getvalue());print(json.dumps(proof))
    if not proof['passed'] or not proof['production_unchanged']:raise SystemExit(1)
if __name__=='__main__':main()
