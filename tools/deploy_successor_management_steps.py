"""Bounded management steps; ephemeral manager, no consumer/App restart."""
from pathlib import Path
from tools import deploy_management_snapshot as deployment


def main():
    deployment.LABEL = 'successor_management_steps'
    deployment.STAGE = Path('/tmp/successor_management_steps_stage')
    deployment.EXPECTED_STAGE = 230
    deployment.EXPECTED_INSTALLED = 95
    deployment.EXTRA_EVIDENCE = {'normal_stop_step_budget_seconds': 15,
        'legacy_safety_budget_seconds': 60, 'same_entry_corridor': True,
        'lock_released_between_normal_stops': True, 'fresh_post_action_read_publication': True}
    deployment.FILES = ['execution_layer_v4/src/successor_management_steps_v2.py',
        'execution_layer_v4/profit_lock_mirror_once.py',
        'execution_layer_v4/tests/test_successor_management_steps_v2.py']
    deployment.MODULES += ['execution_layer_v4.tests.test_management_flat_evidence',
        'execution_layer_v4.tests.test_successor_stop_moves_v2',
        'execution_layer_v4.tests.test_successor_management_steps_v2']
    deployment.main()


if __name__ == '__main__': main()
