"""GET-only candidate isolation; established protected consumer refresh path."""
from pathlib import Path
import sys


def main():
    if len(sys.argv)>1 and sys.argv[1]=='stage':
        from tools import deploy_management_snapshot as deployment
        deployment.LABEL='successor_read_isolation'
        deployment.STAGE=Path('/tmp/successor_read_isolation_stage')
        deployment.EXPECTED_STAGE=236
        deployment.FILES=['execution_layer_v4/successor_demo_consumer_v2.py',
                          'execution_layer_v4/tests/test_successor_full_prefetch_v2.py']
        deployment.MODULES+=['execution_layer_v4.tests.test_management_flat_evidence',
            'execution_layer_v4.tests.test_successor_stop_moves_v2',
            'execution_layer_v4.tests.test_successor_management_steps_v2']
        deployment.main()
        return
    from tools import deploy_shared_initial_account as deployment
    deployment.LABEL='successor_read_isolation'
    deployment.main()


if __name__=='__main__':main()
