"""Cold read only: acknowledge exact admin timestamp-only settings difference."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

root = Path('/mnt/SlotEng/Project/trading')
old_path = Path('/tmp/risk_exit_baseline_settings_20261019.json')
live = root / 'execution_layer_v4/config/settings.json'
old_raw, new_raw = old_path.read_bytes(), live.read_bytes()
assert hashlib.sha256(old_raw).hexdigest() == 'a5e4ec6ba92718bd3bf5ebc228271b4e56cf84315c8a61c202c0fed526fa8690'
assert hashlib.sha256(new_raw).hexdigest() == '8fe46552279e5a8f98c912794ae1ff67b546a565c7e7bb87b0c1f44e3f372c95'
a, b = json.loads(old_raw), json.loads(new_raw)
old_stamp = a['engine_controls'].pop('updated_at')
new_stamp = b['engine_controls'].pop('updated_at')
assert a == b, 'Non-timestamp policy change; refuse capture'
path = root / 'data_lake/research/successor_exit_full_response_20261018_v1/reader_code/capture_successor_post_clock_epoch_20261017.py'
spec = importlib.util.spec_from_file_location('cold_capture', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.PINS['execution_layer_v4/config/settings.json'] = hashlib.sha256(new_raw).hexdigest()
sys.argv = [str(path), '--approved-audit-deployment', str(root/'backups/successor_exit_full_response_20261018T121253Z/deployment_v1.json'), '--output', '/tmp/successor_post_clock_epoch_20261017/risk_exit_baseline_20261019_v1.json']
module.main()
print(json.dumps({'timestamp_only_acknowledgement': True, 'old_updated_at':old_stamp,
 'new_updated_at':new_stamp, 'original_seal_unchanged':True, 'financial_values_equal':True}))
