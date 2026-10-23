"""Exact tested rejection child, retaining the prior 24-file evidence chain."""
import hashlib,json
from pathlib import Path
BASELINE={'execution_layer_v4/src/successor_dispatch_v2.py':'999cb1b91db394e32e47dec633646cefef0a8ee1779c748e18a58b07424024d9',
          'execution_layer_v4/src/successor_reservations_v2.py':'9ae685d81c87b0018d923799240e6d394ebc446f204421eceaf239f39affaa60'}
def validate_rejection_installed(root,backup,proof,validate_parent,successors=()):
    root,backup=Path(root),Path(backup)
    stage=json.loads((backup/'staging-proof.json').read_text())
    parent=Path(proof.get('predecessor_backup') or '.')
    hashes=proof.get('installed_hashes',{})
    if (backup.resolve().parent!=(root/'backups').resolve()
        or parent.resolve().parent!=(root/'backups').resolve() or parent.resolve()==backup.resolve()
        or not parent.name.startswith('external_recovery_integration_install_')
        or proof.get('passed') is not True or proof.get('tests')!=90 or proof.get('skips')!=0
        or proof.get('original_hashes')!=BASELINE or set(hashes)!=set(BASELINE)
        or proof.get('exchange_writes')!=0 or proof.get('ledger_restored') is not False
        or stage.get('passed') is not True or stage.get('canonical_unchanged') is not True
        or stage.get('baseline')!=BASELINE or stage.get('staged_hashes')!=hashes
        or stage.get('result_lines')!=['{"tests": 90, "skips": 0, "passed": true}']
        or stage.get('network')!='none'
        or any(hashlib.sha256((root/name).read_bytes()).hexdigest()!=value for name,value in hashes.items())):
        raise ValueError('exact_definitive_rejection_generation_required')
    original=validate_parent(root,parent,(proof,)+tuple(successors))
    return dict(stage,hashes={**original['hashes'],**hashes})
