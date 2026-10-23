"""Run staged UI and cash regressions in the installed UI dependency image."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest

STAGE = Path('/tmp/successor_ui_scopes_20261017')
ROOT = Path('/srv/ai-server/trading')
sys.path.insert(0, str(ROOT))
import execution_layer_v4.tests
import tools
execution_layer_v4.tests.__path__ = [str(STAGE / 'execution_layer_v4/tests'), *execution_layer_v4.tests.__path__]
tools.__path__ = [str(STAGE / 'tools'), *tools.__path__]


def main():
    suite = unittest.defaultTestLoader.loadTestsFromNames([
        'execution_layer_v4.tests.test_ui_closed_source_scope',
        'execution_layer_v4.tests.test_successor_evaluation_v2',
        'execution_layer_v4.tests.test_operator_intervention_projection',
        'tools.test_successor_post_clock_epoch_20261017',
    ])
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    assert result.wasSuccessful() and result.testsRun == 28 and not result.skipped
    import inspect
    import gunicorn.http.wsgi
    assert 'gunicorn.socket' in inspect.getsource(gunicorn.http.wsgi.default_environ)
    capture = STAGE / 'data_lake/research/successor_post_clock_epoch_20261017_v1'
    subprocess.run([sys.executable, str(STAGE / 'tools/verify_successor_ui_scopes_20261017.py'),
                    str(STAGE / 'execution_layer_v4/ui/app.py'), str(capture / 'canonical_scope_v1.json')], check=True)
    from tools.analyze_successor_post_clock_epoch_20261017 import analyze, PIN
    raw = (capture / 'capture_v1.json').read_bytes()
    assert hashlib.sha256(raw).hexdigest() == PIN
    analysis = analyze(json.loads(raw)); analysis['input_sha256'] = PIN
    assert analysis == json.loads((capture / 'analysis_v1.json').read_text()), 'complete_epoch_parity'
    names = ['execution_layer_v4/ui/app.py', 'execution_layer_v4/ui/static/app.js',
             'execution_layer_v4/ui/templates/index.html']
    proof = dict(tests_passed=28, cold_scope_passed=True, epoch_parity=True,
                 files={name: hashlib.sha256((STAGE / name).read_bytes()).hexdigest() for name in names})
    (STAGE / 'staged_verification.json').write_text(json.dumps(proof, indent=2))
    print(json.dumps(proof))


if __name__ == '__main__':
    main()
