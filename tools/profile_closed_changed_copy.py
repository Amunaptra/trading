"""Time changed publication on a locked DB copy; never mutate live financial data."""
from datetime import datetime, timezone
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import time
import subprocess
import sys
import types

from tools.deploy_closed_hot_first import ROOT, sync_lock
from execution_layer_v4 import materialize_closed_trades_duckdb as module


def main():
    global module
    parser=argparse.ArgumentParser()
    parser.add_argument('--session-stage-proof',type=Path)
    args=parser.parse_args()
    stage_proof=None
    if args.session_stage_proof:
        proof_path=args.session_stage_proof.resolve()
        if proof_path.parent.parent != ROOT/'backups' or not proof_path.parent.name.startswith('closed_session_staging_'):
            raise ValueError('exact_session_staging_proof_required')
        stage_proof=json.loads(proof_path.read_text())
        if stage_proof.get('passed') is not True or stage_proof.get('tests')!=93 or stage_proof.get('skips')!=0:
            raise ValueError('session_93_tests_required')
        for rel,expected in stage_proof['baseline'].items():
            if hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()!=expected:
                raise ValueError('session_live_preimage_drift')
        for rel,expected in stage_proof['hashes'].items():
            if hashlib.sha256((Path('/tmp/closed_session_stage')/Path(rel).name).read_bytes()).hexdigest()!=expected:
                raise ValueError('session_staged_source_drift')
        relative='execution_layer_v4/materialize_closed_trades_duckdb.py'
        module=types.ModuleType('isolated_session_materializer')
        module.__package__='execution_layer_v4';module.__file__=str(ROOT/relative)
        exec(compile((Path('/tmp/closed_session_stage')/Path(relative).name).read_bytes(),module.__file__,'exec'),module.__dict__)
    live_db = ROOT / 'data_lake/duckdb/trading_research.duckdb'
    live_ledger = ROOT / 'execution_layer_v4/runtime/closed_trades.jsonl'
    workspace = ROOT / 'backups'
    # A disk-backed isolated directory, not NAS RAM-backed /tmp.
    with tempfile.TemporaryDirectory(prefix='closed_changed_profile_', dir=workspace) as folder:
        isolated = Path(folder)
        database = isolated / 'data_lake/duckdb/trading_research.duckdb'
        ledger = isolated / 'execution_layer_v4/runtime/closed_trades.jsonl'
        database.parent.mkdir(parents=True)
        ledger.parent.mkdir(parents=True)
        print(json.dumps(dict(status='WAITING_EXISTING_SYNC_LOCK_COPY_ONLY')), flush=True)
        with sync_lock():
            if live_ledger.stat().st_size > 16777216:
                raise ValueError('ledger_copy_bound')
            if live_db.stat().st_size > 17179869184:
                raise ValueError('database_copy_bound')
            if shutil.disk_usage(workspace).free < live_db.stat().st_size * 2 + 1073741824:
                raise ValueError('insufficient_disk_copy_headroom')
            # The read-only DuckDB handle excludes concurrent external writers.
            # Refuse a WAL-bearing snapshot rather than inventing recovery semantics.
            with module.duckdb.connect(str(live_db), read_only=True):
                wal = Path(str(live_db) + '.wal')
                if wal.exists() and wal.stat().st_size:
                    raise ValueError('nonempty_wal_copy_refused')
                before = (live_db.stat().st_size, live_db.stat().st_mtime_ns)
                snapshot = live_ledger.read_bytes()
                # Preserve sparse research-file holes instead of expanding an
                # 817MiB allocation into an 8.3GiB diagnostic write.
                subprocess.run(['cp','--reflink=auto','--sparse=always','--',str(live_db),str(database)],
                               check=True,timeout=120)
                ledger.write_bytes(snapshot)
                if before != (live_db.stat().st_size, live_db.stat().st_mtime_ns):
                    raise ValueError('live_database_changed_during_copy')
        original_connect = module.duckdb.connect
        cases = []
        class TimedConnection:
            def __init__(self, connection):
                self.connection = connection
            def invoke(self, method, *args, **kwargs):
                began = time.perf_counter()
                try:
                    return getattr(self.connection, method)(*args, **kwargs)
                finally:
                    label = ' '.join(str(args[0]).split()[:8]) if args else method
                    timings.append(dict(method=method, label=label,
                                        seconds=time.perf_counter()-began))
            def execute(self, *args, **kwargs):
                self.invoke('execute', *args, **kwargs)
                return self
            def executemany(self, *args, **kwargs):
                self.invoke('executemany', *args, **kwargs)
                return self
            def fetchall(self):
                return self.invoke('fetchall')
            def close(self):
                return self.invoke('close')
        rows = [json.loads(line) for line in snapshot.decode('utf-8-sig').splitlines() if line.strip()]
        if len(rows) < 9:
            raise ValueError('nine_existing_rows_required')
        timings=[];session=None;shutdown=[]
        def timed_connect(path, *args, **kwargs):
            if Path(path).resolve() != database.resolve():
                raise ValueError('profiling_write_outside_isolated_database')
            began = time.perf_counter()
            connection = original_connect(path, *args, **kwargs)
            timings.append(dict(method='connect', seconds=time.perf_counter()-began))
            return TimedConnection(connection)
        module.duckdb.connect = timed_connect
        try:
            if stage_proof:
                session=module.ClosedTradeMaterializationSession(isolated).__enter__()
            for name, changed in [('copied_metadata_alignment', 0), ('one_payload_update', 1),
                                  ('nine_payload_updates', 9), ('unchanged', 0)]:
                if changed:
                    for row in rows[:changed]:
                        row['_isolated_profile_marker'] = name
                    ledger.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows), encoding='utf-8')
                timings = []
                began = time.perf_counter()
                result = module.materialize(isolated,session=session) if session else module.materialize(isolated)
                case = dict(name=name, elapsed_seconds=time.perf_counter()-began,
                            result=result, timings=timings)
                if not all(result['parity'].values()):
                    raise ValueError('isolated_financial_parity_failed')
                cases.append(case)
                print(json.dumps(case), flush=True)
        finally:
            try:
                if session:
                    timings=shutdown
                    session.__exit__(*sys.exc_info())
            finally:
                module.duckdb.connect = original_connect
        payload = dict(cases=cases, source_sha256=hashlib.sha256(snapshot).hexdigest(),
                       copied_database_logical_bytes=before[0], exchange_calls=0,
                       live_financial_writes=0, live_database_written=False,
                       session_shutdown_timings=shutdown,session_stage_proof=stage_proof,
                       note='Changed existing payload markers only in isolated copy; not live latency proof.')
    report = ROOT / 'research_lab/reports' / ('closed_changed_copy_profile_' +
        datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '.json')
    report.write_text(json.dumps(payload, indent=2), encoding='utf-8')
    print(json.dumps(dict(report=str(report))), flush=True)


if __name__ == '__main__':
    main()
