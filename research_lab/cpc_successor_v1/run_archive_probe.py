"""Filesystem-local archival recovery proof; no natural cohort writes."""
import json
import tempfile
from pathlib import Path

from .capture_store import CaptureStore
from .forward_ledger import ForwardLedger
from .mark_archive import archive_batch, read_archive


def probe(root):
    parent = root / 'data_lake/cpc_successor'
    with tempfile.TemporaryDirectory(prefix='.archive_probe_', dir=parent) as folder:
        base = Path(folder)
        store = CaptureStore(base / 'marks.sqlite')
        ledger = ForwardLedger(base / 'forward.sqlite')
        store.append_mark({'e': 'markPriceUpdate', 's': 'BTCUSDT', 'E': 1000, 'p': '100'},
                          received_ms=1001, allowed_symbols={'BTCUSDT'})
        def crash(_):
            raise RuntimeError('simulated_after_publication')
        try:
            archive_batch(store, ledger, base / 'archive', now_ms=200_000_000,
                          retention_ms=172_800_000, after_publish=crash)
        except RuntimeError:
            pass
        preserved = len(store.events('BTCUSDT', 0, 2000, limit=2)) == 1
        result = archive_batch(store, ledger, base / 'archive', now_ms=200_000_000,
                               retention_ms=172_800_000)
        verified = len(read_archive(Path(result['archive_file']))) == 1
        return {'schema_version': 'CPCSuccessorArchiveProbeV1',
            'status': 'RECOVERED' if preserved and verified and result['archived_records'] == 1 else 'FAILED',
            'preserved_before_retry': preserved, 'verified_archived_records': 1 if verified else 0,
            'remaining_hot_records': len(store.events('BTCUSDT', 0, 2000, limit=2)),
            'persistent_forward_rows': 0, 'exchange_writes': 0,
            'runtime_authority': 'NONE', 'execution_authority': 'NONE'}


if __name__ == '__main__':
    print(json.dumps(probe(Path(__file__).resolve().parents[2]), sort_keys=True))
