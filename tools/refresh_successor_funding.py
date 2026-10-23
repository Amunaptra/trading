"""Cold single-flight funding refresh; never on order/critical close path."""
import argparse
import json
import time
from pathlib import Path


def atomic(path,payload):
    pending=path.with_name(path.name+'.pending')
    pending.write_text(json.dumps(payload,ensure_ascii=False,separators=(',',':')))
    pending.replace(path)


def refresh(root,collect,now_ms):
    from execution_layer_v4.src.successor_funding_projection import index_receipt
    import fcntl
    directory=root/'research_lab/runtime/successor_funding';directory.mkdir(parents=True,exist_ok=True)
    with (directory/'refresh.lock').open('a+') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return dict(status='SKIPPED_BUSY',exchange_writes=0)
        state=directory/'refresh_status.json'
        try:
            raw=state.read_bytes()
            prior=json.loads(raw) if len(raw)<=16384 else {}
        except (OSError,ValueError):prior={}
        last=prior.get('attempt_at_ms')
        if type(last) is int and 0<=now_ms-last<300000:
            return dict(status='NOT_DUE',exchange_writes=0)
        atomic(state,dict(status='READING',attempt_at_ms=now_ms,exchange_writes=0))
        try:
            report,receipt=collect(root)
            index,asof=index_receipt(receipt,int(time.time()*1000))
            if len(json.dumps(receipt).encode())>8*1024*1024:raise ValueError('receipt_exceeds_bound')
            atomic(directory/'latest.json',receipt)
            result=dict(status='UPDATED',attempt_at_ms=now_ms,asof_ms=asof,report=str(report),
                        owner_count=len(index),exchange_writes=0,ledger_writes=0)
        except Exception as exc:
            # Never disclose signed request URL, credentials or exception body.
            result=dict(status='READ_FAILED_PRIOR_SNAPSHOT_RETAINED',attempt_at_ms=now_ms,
                        error_type=type(exc).__name__,exchange_writes=0,ledger_writes=0)
        atomic(state,result);return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('/srv/ai-server/trading'));a=p.parse_args()
    from tools.reconcile_successor_funding import collect
    print(json.dumps(refresh(a.root,collect,int(time.time()*1000))))

if __name__=='__main__':main()
