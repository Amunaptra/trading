"""Profile fresh processes against an isolated ledger copy; no live DB writes."""
import argparse
import cProfile
import json
from pathlib import Path
import pstats
import shutil
import subprocess
import sys
import tempfile
import time


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--isolated-root',type=Path)
    parser.add_argument('--live-profile-once',action='store_true');args=parser.parse_args()
    if args.live_profile_once:
        # Run ONE normal materialization inside the established sync owner lock.
        # This is not a second concurrent writer and sends no exchange requests.
        import fcntl
        from execution_layer_v4 import materialize_closed_trades_duckdb as module
        timings=[];connect=module.duckdb.connect
        class TimedConnection:
            def __init__(self,connection):self.connection=connection
            def timed(self,method,*args,**kwargs):
                began=time.perf_counter()
                try:return getattr(self.connection,method)(*args,**kwargs)
                finally:
                    label=' '.join(str(args[0]).split()[:5]) if args and method in ('execute','executemany') else method
                    timings.append(dict(method=method,label=label,seconds=time.perf_counter()-began))
            def execute(self,*args,**kwargs):self.timed('execute',*args,**kwargs);return self
            def executemany(self,*args,**kwargs):self.timed('executemany',*args,**kwargs);return self
            def fetchall(self):return self.timed('fetchall')
            def close(self):return self.timed('close')
        def timed_connect(*args,**kwargs):
            began=time.perf_counter();connection=connect(*args,**kwargs)
            timings.append(dict(method='connect',seconds=time.perf_counter()-began))
            return TimedConnection(connection)
        print(json.dumps(dict(status='WAITING_EXISTING_SYNC_LOCK')),flush=True)
        with open('/tmp/execution-layer-v4-sync.lock','a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            module.duckdb.connect=timed_connect
            try:
                began=time.perf_counter();result=module.materialize(Path('/srv/ai-server/trading'))
                payload=dict(elapsed_seconds=time.perf_counter()-began,result=result,timings=timings,
                    exchange_calls=0,exchange_writes=0,normal_db_materialization=True)
            finally:module.duckdb.connect=connect
        from datetime import datetime,timezone
        report=Path('/srv/ai-server/trading/research_lab/reports')/('materializer_profile_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
        report.write_text(json.dumps(payload,indent=2))
        print(json.dumps(dict(report=str(report),**payload)),flush=True)
        return
    if args.isolated_root:
        root=args.isolated_root.resolve()
        if root.parent!=Path('/tmp') or not root.name.startswith('closed_materializer_profile_'):
            raise ValueError('exact_isolated_profile_root_required')
        profile=cProfile.Profile();profile.enable();started=time.perf_counter()
        from execution_layer_v4.materialize_closed_trades_duckdb import materialize
        imported=time.perf_counter()
        result=materialize(root);elapsed=time.perf_counter()-started;profile.disable()
        stats=pstats.Stats(profile)
        rows=sorted(stats.stats.items(),key=lambda item:item[1][3],reverse=True)[:18]
        print(json.dumps(dict(elapsed_seconds=elapsed,import_seconds=imported-started,
            materialize_seconds=elapsed-(imported-started),result=result,
            profile=[dict(function=str(key),calls=value[1],self_seconds=value[2],cumulative_seconds=value[3])
                for key,value in rows])))
        return
    source=Path('/srv/ai-server/trading/execution_layer_v4/runtime/closed_trades.jsonl')
    if source.stat().st_size>16777216:raise ValueError('profile_ledger_copy_bound')
    with tempfile.TemporaryDirectory(prefix='closed_materializer_profile_',dir='/tmp') as folder:
        root=Path(folder);runtime=root/'execution_layer_v4/runtime';runtime.mkdir(parents=True)
        shutil.copyfile(source,runtime/'closed_trades.jsonl')
        for label in ('initial_changed','unchanged_new_process'):
            result=subprocess.run([sys.executable,__file__,'--isolated-root',str(root)],
                capture_output=True,text=True,timeout=45,check=True)
            print(json.dumps(dict(case=label,proof=json.loads(result.stdout),live_database_written=False)),flush=True)


if __name__=='__main__':main()
