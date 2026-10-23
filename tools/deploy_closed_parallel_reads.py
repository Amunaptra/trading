"""Bounded close GET parallelism; existing sync lock, code-only rollback."""
from pathlib import Path
import argparse
import hashlib
import json
import sys


def main():
    from tools import deploy_closed_hot_first as deployment
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--actual-proof', type=Path)
    args, remaining = parser.parse_known_args()
    sys.argv = [sys.argv[0]] + remaining
    deployment.LABEL = 'closed_parallel_reads'
    deployment.STAGE = Path('/tmp/closed_parallel_reads_stage')
    deployment.EXPECTED_TESTS = 59
    deployment.FILES = ['execution_layer_v4/sync_closed_trades_once.py',
                        'execution_layer_v4/tests/test_closed_parallel_reads.py']
    deployment.MODULES += ['tools.test_closed_cadence_recovery',
                          'execution_layer_v4.tests.test_closed_parallel_reads']
    deployment.EXTRA_EVIDENCE = dict(bounded_get_workers=4, single_financial_writer=True,
        full_attribution_bounds_preserved=True, no_speculative_algo_reads=True, bounded_transport_get_retry=1,
        financial_history_untouched=True, entry_and_protection_source_untouched=True)
    if remaining and remaining[0] == 'install':
        if args.actual_proof is None or not args.actual_proof.resolve().is_relative_to(deployment.ROOT/'backups'):
            raise ValueError('actual_read_only_parity_proof_required')
        actual = json.loads(args.actual_proof.read_text())
        sync = 'execution_layer_v4/sync_closed_trades_once.py'
        if (actual.get('passed') is not True or actual.get('real_closed_rows') != 8
                or actual.get('same_full_rows_as_preimage') is not True
                or actual.get('same_logical_get_multiset') is not True
                or actual.get('exchange_writes') != 0 or actual.get('orders_opened') != 0
                or actual.get('canonical_history_written') is not False
                or actual.get('metrics', {}).get('quality') != 'OK'
                or actual.get('source_sha') != hashlib.sha256((deployment.STAGE/'sync_closed_trades_once.py').read_bytes()).hexdigest()
                or actual.get('preimage_sha') != hashlib.sha256((deployment.ROOT/sync).read_bytes()).hexdigest()):
            raise ValueError('actual_eight_close_parity_not_proven')
        deployment.EXTRA_EVIDENCE.update(actual_read_only_proof=str(args.actual_proof),
            actual_closed_rows=8, actual_projection_parity=True)
    deployment.main()


if __name__ == '__main__':
    main()
