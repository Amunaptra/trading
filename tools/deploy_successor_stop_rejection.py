"""Narrow journal fix, using the existing protected child cutover unchanged."""
from pathlib import Path
import sys
import subprocess
from tools import deploy_management_snapshot as deployment
from tools import deploy_successor_stop_moves as protected


def main():
    deployment.LABEL = 'successor_stop_rejection'
    deployment.STAGE = Path('/tmp/successor_stop_rejection_stage')
    deployment.EXPECTED_STAGE = 243
    deployment.EXPECTED_INSTALLED = 102
    deployment.EXTRA_EVIDENCE = {'explicit_rejection_code': -2021,
        'explicit_rejection_http_status': 400, 'unchanged_rejected_stop_not_resubmitted': True,
        'unknown_stop_outcome_kept_pending': True, 'original_protection_preserved': True}
    deployment.FILES = ['execution_layer_v4/src/successor_stop_moves_v2.py',
        'execution_layer_v4/tests/test_successor_stop_moves_v2.py']
    deployment.MODULES += ['execution_layer_v4.tests.test_management_flat_evidence',
        'execution_layer_v4.tests.test_successor_stop_moves_v2',
        'execution_layer_v4.tests.test_successor_management_steps_v2']
    if len(sys.argv) > 1 and sys.argv[1] == 'stage':
        deployment.main()
    else:
        result = subprocess.run(['python3', '-m', 'unittest', 'tools.test_successor_stop_rejection_cutover'],
            cwd=deployment.ROOT, capture_output=True, text=True, timeout=15)
        if result.returncode or 'Ran 3 tests' not in result.stderr or 'skipped=' in result.stderr:
            raise ValueError('pending_preserving_cutover_tests_required')
        deployment.EXTRA_EVIDENCE['pending_refresh_tests'] = 3
        protected.ALLOW_EXISTING_PENDING = True
        protected.cutover()


if __name__ == '__main__': main()
