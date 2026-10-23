"""Read-only actual-source probe: no HTTP, no research cohort insertion."""
import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from .funding import _raw_record, AUTHORITY


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--project-root', type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    root = args.project_root.resolve()
    uri = (root/'data_lake/cache/shared_public_market.sqlite').as_uri()+'?mode=ro'
    with closing(sqlite3.connect(uri, uri=True)) as db:
        row = db.execute('SELECT payload FROM observations WHERE kind="funding" AND symbol="BTCUSDT" ORDER BY event DESC LIMIT 1').fetchone()
    if row is None:
        raise ValueError('funding_probe_source_missing')
    result = _raw_record(root, json.loads(row[0]))
    print(json.dumps(dict(status='SOURCE_VERIFIED', symbol='BTCUSDT', settlement=result,
                         exchange_requests=0, exchange_writes=0, cohort_insertions=0, **AUTHORITY), sort_keys=True))


if __name__ == '__main__':
    main()
