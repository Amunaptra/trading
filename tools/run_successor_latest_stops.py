"""Read-only subprocess launcher; generated evidence saved only in cold stage."""
import hashlib
import json
from pathlib import Path
import subprocess
import argparse

STAGE=Path('/tmp/successor_impulse_origin_20261010')


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();target=args.output.resolve()
    if target.parent!=STAGE or target.suffix!='.json' or target.exists():raise ValueError('new_staged_snapshot_required')
    source=STAGE/'successor_current_loss_delta_20261012T0105_v1.json'
    raw=source.read_bytes();snapshot=json.loads(raw)
    script=(STAGE/'tools/audit_successor_latest_stops.py').read_bytes()
    code=script+b'\nmain('+repr(snapshot).encode()+b')\n'
    done=subprocess.run(['docker','exec','-i','-w','/srv/ai-server/trading','ix-trading-v4-manager-1','python','-'],
        input=code,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=180)
    if done.returncode!=0:
        raise RuntimeError('readonly_child_failed_exit_'+str(done.returncode))
    if len(done.stdout)>512*1024:raise ValueError('output_bound')
    result=json.loads(done.stdout)
    result.update(snapshot_sha256=hashlib.sha256(raw).hexdigest(),auditor_sha256=hashlib.sha256(script).hexdigest())
    with target.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps(dict(captured_at=result['captured_at'],passed=result['passed'],signed_demo_gets=result['signed_demo_gets'],
        rows=[{k:v for k,v in r.items() if k!='read_evidence'} for r in result['rows']])))


if __name__=='__main__':main()
