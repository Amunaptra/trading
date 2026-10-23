"""Bounded ledger-change wakeup for the existing financial sync publisher.

The file timestamp is only a scheduling hint, never a position/closure fact.
No database history reads, exchange calls, ledger writes or persistent loop.
"""
import argparse
import fcntl
import json
import os
from pathlib import Path
import subprocess
import time


def stamp(path):
    if path.is_symlink():raise ValueError('ledger_hint_symlink_rejected')
    try:
        value=path.stat()
        return [value.st_mtime_ns,value.st_size,value.st_ino]
    except FileNotFoundError:return None


def watch(path,baseline,dispatch,*,seconds=30,poll=.5,clock=time.monotonic,sleep=time.sleep):
    until=clock()+seconds
    busy=0
    while clock()<until:
        current=stamp(path)
        if current is not None and current!=baseline:
            result=dispatch()
            # EX_TEMPFAIL means the existing publisher never acquired its
            # lock. Keep the original hint pending, within this same window;
            # do not acknowledge a publication that did not run.
            if result.get('returncode')!=75:
                return dict(status='LEDGER_CHANGE_DISPATCHED' if result.get('returncode')==0
                            else 'LEDGER_CHANGE_DISPATCH_FAILED',result=result,
                            lock_busy_retries=busy,exchange_calls_by_watcher=0)
            busy+=1
        sleep(min(poll,max(0,until-clock())))
    return dict(status='LOCK_BUSY_WINDOW_EXPIRED' if busy else 'WATCH_WINDOW_EXPIRED',
                lock_busy_retries=busy,exchange_calls_by_watcher=0)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--baseline',required=True)
    parser.add_argument('--lock-path',type=Path,default=Path('/tmp/execution-layer-v4-close-wake.lock'))
    args=parser.parse_args()
    root=args.root.resolve();baseline=json.loads(args.baseline)
    if baseline is not None and (not isinstance(baseline,list) or len(baseline)!=3
            or not all(type(v) is int and v>=0 for v in baseline)):
        raise ValueError('bounded_file_stamp_required')
    # Namespace follows the existing container. This lock is separate from
    # the financial lock and is never inherited by the child sync publisher.
    with args.lock_path.open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return
        def dispatch():
            # Exactly one invocation; existing script owns the financial lock.
            # Event mode NEVER spawns another watcher. No recursive scheduler.
            result=subprocess.run(['bash',str(root/'run_sync_once.sh'),'--event-trigger'],
                cwd=root,stdin=subprocess.DEVNULL,timeout=125,close_fds=True)
            return dict(returncode=result.returncode)
        result=watch(root/'runtime/successor_reservations_v2.sqlite3',baseline,dispatch)
        print(json.dumps(result),flush=True)


if __name__=='__main__':main()
