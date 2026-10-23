"""Recover only rebuildable closed-scan cadence; same sync lock, no restart."""
from pathlib import Path


def retain_cache_for_rollback(root, backup):
    """Old reader need not understand V2. Retain cache, resume ordinary due scan.

    Only a scheduling cache is moved, never a ledger or closed-trade database.
    Caller owns existing sync lock and has checked every code preimage.
    """
    cache=root/'execution_layer_v4/runtime/closed_legacy_scan_cadence.json'
    saved=backup/'cadence-before-rollback.json'
    if cache.is_symlink() or (cache.exists() and not cache.is_file()):
        raise ValueError('cadence_not_regular_file_no_rollback')
    if cache.exists():
        if saved.exists():raise ValueError('cadence_rollback_backup_already_exists')
        cache.replace(saved)


def main():
    from tools import deploy_closed_hot_first as deployment
    deployment.LABEL='closed_cadence_recovery'
    deployment.STAGE=Path('/tmp/closed_cadence_recovery_stage')
    deployment.EXPECTED_TESTS=40
    deployment.FILES=['execution_layer_v4/sync_closed_trades_once.py',
                      'execution_layer_v4/tests/test_closed_hot_first.py']
    deployment.MODULES+=['tools.test_closed_cadence_recovery']
    deployment.EXTRA_EVIDENCE=dict(cadence_self_recovery=True,repair_cycle_is_hot_only=True,
        recovery_defer_uses_existing_interval=True,financial_history_untouched=True)
    deployment.BEFORE_ROLLBACK=lambda backup:retain_cache_for_rollback(deployment.ROOT,backup)
    deployment.main()


if __name__=='__main__':main()
