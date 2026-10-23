"""Temporary NAS cold-stage runner; no production writes or network APIs."""
import hashlib
import json
from pathlib import Path
import sys

BASE = Path('/tmp/successor_heartbeat_20261018T0245')
sys.path.insert(0, str(BASE))
import capture_sources

for path in sorted(BASE.glob('*/capture.json')):
    capture_sources.main(capture_path=path,
        input_pin=hashlib.sha256(path.read_bytes()).hexdigest(),
        expected_count=len(json.loads(path.read_bytes())['owners']), stage=path.parent)
