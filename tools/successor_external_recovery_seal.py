"""Read-only, exact evidence chain for the external full-close code generation."""
import hashlib
from pathlib import Path
from tools.deploy_external_recovery_integration import BASELINE, SEALED, validated_sources


def external_recovery_valid(root, proof, stage, replay, enabled, log, successors=()):
    try:
        hashes = validated_sources(stage, replay, log)
        if (proof.get('passed') is not True or proof.get('tests') != 106 or proof.get('skips') != 0
                or proof.get('original_hashes') != BASELINE or proof.get('installed_hashes') != hashes
                or proof.get('sealed_unchanged') != SEALED or proof.get('external_recovery_atomic') is not True
                or proof.get('exchange_writes_by_tool') != 0 or proof.get('ledger_restored') is not False
                or proof.get('app_restarts') != 0 or proof.get('orders_enabled') is not False
                or enabled.get('original_policy_restored_exact') is not True
                or enabled.get('exchange_writes_by_tool') != 0
                or type(proof.get('child_pid')) is not int or proof['child_pid'] <= 0):
            return False
        return all(hashlib.sha256((Path(root) / name).read_bytes()).hexdigest() == expected
                   or any(s.get('original_hashes',{}).get(name)==expected
                       and s.get('installed_hashes',{}).get(name)==hashlib.sha256((Path(root)/name).read_bytes()).hexdigest()
                       for s in successors)
                   for name, expected in {**hashes, **SEALED}.items())
    except (ValueError, KeyError, TypeError, OSError):
        return False


def validate_external_recovery_installed(root, backup, proof, validate_parent, successors=()):
    import json
    root, backup = Path(root), Path(backup)
    if backup.resolve().parent != (root / 'backups').resolve():
        raise ValueError('exact_external_recovery_backup_required')
    stage = json.loads((backup / 'staging-proof.json').read_text())
    enabled = json.loads((backup / 'enabled.json').read_text())
    replay_path = Path(proof.get('actual_replay') or '.')
    if replay_path.resolve().parent != (root / 'research_lab/reports').resolve():
        raise ValueError('exact_external_replay_path_required')
    replay = json.loads(replay_path.read_text())
    ancestry = json.loads((backup / 'source-ancestry.json').read_text())
    parent = Path(ancestry.get('predecessor_backup') or '.')
    if (parent.resolve().parent != (root / 'backups').resolve()
            or not parent.name.startswith('successor_dns_20') or parent.resolve() == backup.resolve()):
        raise ValueError('exact_external_dns_parent_required')
    if not external_recovery_valid(root, proof, stage, replay, enabled, (backup / 'installed-tests.txt').read_text(),successors):
        raise ValueError('exact_external_recovery_evidence_required')
    from tools.collect_successor_exit_integration_proof import fold_exact_successor
    effective=proof
    for successor in successors:
        effective=fold_exact_successor(effective,successor)
    original = validate_parent(root, parent, (effective,) + tuple(successors))
    return dict(stage, hashes={**original['hashes'], **proof['installed_hashes']})
