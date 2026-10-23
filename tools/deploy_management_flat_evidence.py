"""Reuse the established staged/locked management deployment and rollback."""
from pathlib import Path
from tools import deploy_management_snapshot as deployment


def main():
    deployment.LABEL = 'management_flat_evidence'
    deployment.STAGE = Path('/tmp/management_flat_evidence_stage')
    deployment.EXPECTED_STAGE = 202
    deployment.EXPECTED_INSTALLED = 67
    deployment.EXTRA_EVIDENCE = {'authenticated_flat_evidence_required': True,
        'closed_preparation_siblings_skip_only_when_authenticated': True}
    deployment.FILES = ['execution_layer_v4/profit_lock_mirror_once.py',
        'execution_layer_v4/tests/test_management_position_snapshot.py',
        'execution_layer_v4/tests/test_management_flat_evidence.py']
    deployment.MODULES = deployment.MODULES + ['execution_layer_v4.tests.test_management_flat_evidence']
    deployment.main()


if __name__ == '__main__': main()
