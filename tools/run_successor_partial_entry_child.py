import hashlib
import json
from pathlib import Path
import subprocess
STAGE=Path('/tmp/successor_impulse_origin_20261010')


def main():
    raw=(STAGE/'successor_current_loss_delta_20261012T1625_v1.json').read_bytes();snapshot=json.loads(raw)
    cid='e083d65c78faccd5ab425d9fc8e7cd29a12f213e000c782630f61cd7df1d3297'
    rows=[r for r in snapshot['new_rows'] if r['successor_candidate_id']==cid]
    if len(rows)!=1:raise ValueError('exact_case')
    script=(STAGE/'tools/audit_successor_partial_entry_child.py').read_bytes()
    done=subprocess.run(['docker','exec','-i','-w','/srv/ai-server/trading','ix-trading-v4-manager-1','python','-'],
        input=script+b'\nmain('+repr(rows[0]).encode()+b','+repr(snapshot['new_owners'][cid]).encode()+b')\n',stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=90)
    if done.returncode!=0:raise RuntimeError('readonly_child_exit_'+str(done.returncode))
    if len(done.stdout)>1024**2:raise ValueError('output_bound')
    r=json.loads(done.stdout);r.update(snapshot_sha256=hashlib.sha256(raw).hexdigest(),child_sha256=hashlib.sha256(script).hexdigest())
    with (STAGE/'successor_partial_entry_audit_20261012_v1.json').open('x',encoding='utf-8') as out:json.dump(r,out,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in r.items() if k not in ('orders','fills','algo')}))


if __name__=='__main__':main()
