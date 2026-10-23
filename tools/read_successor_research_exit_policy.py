"""Read only non-secret exit policy; not proof of historical policy ancestry."""
from pathlib import Path
import hashlib
import json

root = Path('/srv/ai-server/trading')
path = root/'execution_layer_v4/config/settings.json'
raw = path.read_bytes()
if len(raw) > 2*1024**2:
    raise ValueError('settings_resource_bound')
cfg = json.loads(raw).get('profit_lock_mirror') or {}
allowed = ('enabled', 'apply_stop_update', 'cancel_old_stop', 'usdt_profit_lock', 'loss_stop_lock')
print(json.dumps(dict(settings_sha256=hashlib.sha256(raw).hexdigest(),
    current_profit_lock_policy={k: cfg.get(k) for k in allowed},
    role='CURRENT_READ_ONLY_CONFIG_NOT_HISTORICAL_POLICY_PROOF', exchange_requests=0, financial_writes=0)))
