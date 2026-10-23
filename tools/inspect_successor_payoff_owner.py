"""Bounded stored-owner inspection; no exchange or financial writes."""
import json
import sqlite3
from contextlib import closing
from pathlib import Path

ROOT = Path('/srv/ai-server/trading')

if __name__ == '__main__':
    inventory = json.loads((ROOT / 'research_lab/reports/successor_natural_loss_inventory_20261009T185338Z.json').read_text())
    candidate = next(r['successor_candidate_id'] for r in inventory['rows'] if r['outcome'] == 'tp1')
    path = ROOT / 'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
        saved = db.execute('SELECT payload FROM reservations WHERE candidate=?', (candidate,)).fetchone()
    owner = json.loads(saved[0])
    print(json.dumps(owner, indent=2)[:26000])
