"""Read-only source proof diagnostics, no runtime imports with side effects."""
import json
from pathlib import Path
from tools.collect_successor_exit_integration_proof import (
    current_seal_valid,history_checkpoint_valid,volume_retention_valid)

root=Path('/srv/ai-server/trading')
def latest(prefix):
    paths=sorted((root/'backups').glob(prefix+'_20*/proof.json'))
    path=paths[-1]
    return path,json.loads(path.read_bytes()),json.loads((path.parent/'staging-proof.json').read_bytes())

sp,source,ss=latest('successor_public_shards')
cp,checkpoint,cs=latest('successor_history_checkpoint')
vp,volume,vs=latest('successor_volume_retention')
print(json.dumps(dict(source_path=str(sp),checkpoint_path=str(cp),volume_path=str(vp),
    volume_valid=volume_retention_valid(root,volume,vs,checkpoint),
    checkpoint_current_seal=current_seal_valid(root,checkpoint,54,(volume,)),
    checkpoint_valid=history_checkpoint_valid(root,checkpoint,cs,source,(volume,)),
    source=source,checkpoint=checkpoint,checkpoint_stage=cs),indent=2))
