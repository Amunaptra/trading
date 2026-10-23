"""Stage complete batch consumer without granting new live execution authority."""
from pathlib import Path


def main():
    from tools import deploy_management_snapshot as deployment
    deployment.LABEL='successor_batch'
    deployment.STAGE=Path('/tmp/successor_batch_stage')
    deployment.EXPECTED_STAGE=263
    deployment.FILES=['execution_layer_v4/src/successor_batch_v2.py',
        'execution_layer_v4/src/successor_dispatch_v2.py',
        'execution_layer_v4/successor_demo_consumer_v2.py',
        'execution_layer_v4/tests/test_successor_batch_v2.py',
        'execution_layer_v4/tests/test_successor_consumer_parallel_v2.py']
    deployment.MODULES+=['execution_layer_v4.tests.test_management_flat_evidence',
        'execution_layer_v4.tests.test_successor_stop_moves_v2',
        'execution_layer_v4.tests.test_successor_management_steps_v2',
        'execution_layer_v4.tests.test_successor_shared_rules_v2',
        'execution_layer_v4.tests.test_successor_batch_v2',
        'execution_layer_v4.tests.test_successor_consumer_parallel_v2']
    deployment.main()


if __name__=='__main__':main()
