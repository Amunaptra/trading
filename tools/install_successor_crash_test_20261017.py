"""Publish only the previously missing DISK-FAKE test; no service refresh."""
import hashlib
import json
from pathlib import Path
import shutil

ROOT=Path('/srv/ai-server/trading')
SOURCE=Path('/tmp/test_successor_process_crash_v2.py')
TARGET=ROOT/'execution_layer_v4/tests/test_successor_process_crash_v2.py'
EXPECTED='0f1a20b180ae40e5a18a84c92788ab3eeed5b8baf38654d3cd8c1ac32ee7ff4e'
raw=SOURCE.read_bytes()
if hashlib.sha256(raw).hexdigest()!=EXPECTED:raise ValueError('test_stage_pin')
if TARGET.exists() and TARGET.read_bytes()!=raw:raise ValueError('concurrent_test_file_preserved')
if not TARGET.exists():shutil.copy2(SOURCE,TARGET)
backup=ROOT/'backups/successor_quote_lifetime_witness_20261017T105921Z'
record=backup/'added_crash_test.json'
if not record.exists():
    with record.open('x') as stream:json.dump(dict(path=str(TARGET.relative_to(ROOT)),sha256=EXPECTED,
        original_present=False,test_only=True,service_restart=False),stream,sort_keys=True)
print(json.dumps(dict(installed_test=str(TARGET.relative_to(ROOT)),sha256=EXPECTED,
    source_or_policy_changes=0,exchange_requests=0,service_restarts=0)))
