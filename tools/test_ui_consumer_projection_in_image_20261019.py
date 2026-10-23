"""Exact staged UI bytes in actual image; fixture paths redirected, no network."""
import hashlib
import json
from pathlib import Path
import sys
import types
import unittest

STAGE=Path('/tmp/v4_ui_consumer_projection_20261019')
ROOT=Path('/srv/ai-server/trading')
sys.path.insert(0,str(ROOT))
def deny(event,args):
    if event=='socket.connect':raise RuntimeError('network_denied')
sys.addaudithook(deny)
modules=[]
for filename in ['test_ui_coverage_overview.py','test_ui_bounded_transport.py']:
    path=STAGE/filename
    source=path.read_text()
    if filename=='test_ui_coverage_overview.py':
        source=source.replace("ROOT = Path(__file__).resolve().parents[2]",f"ROOT = Path({str(ROOT)!r})")
        source=source.replace("ROOT/'execution_layer_v4/ui/app.py'",f"Path({str(STAGE/'app.py')!r})")
    else:
        source=source.replace("PATH = Path(__file__).resolve().parents[1] / 'ui' / 'app.py'",
                              f"PATH = Path({str(STAGE/'app.py')!r})")
        source=source.replace("UI_ROOT =", "UI_ROOT =")
    module=types.ModuleType('staged_'+path.stem);module.__file__=str(ROOT/'execution_layer_v4/tests'/filename)
    exec(compile(source,str(path),'exec'),module.__dict__)
    modules.append(module)
suite=unittest.defaultTestLoader.loadTestsFromModule(modules[0])
for name,fn in vars(modules[1]).items():
    if name.startswith('test_') and callable(fn):suite.addTest(unittest.FunctionTestCase(fn))
result=unittest.TextTestRunner(verbosity=1).run(suite)
receipt=dict(tests_run=result.testsRun,failures=len(result.failures),errors=len(result.errors),
    skipped=len(result.skipped),network_connect_denied=True,
    app_sha256=hashlib.sha256((STAGE/'app.py').read_bytes()).hexdigest(),
    staged_test_path_only_redirection=True)
(STAGE/'tests.json').write_text(json.dumps(receipt,indent=2))
print(json.dumps(receipt))
if not result.wasSuccessful() or result.skipped:raise SystemExit(1)
