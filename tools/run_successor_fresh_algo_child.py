"""Cold artifact from GET-only ephemeral child; no live filesystem writes."""
import hashlib
import json
from pathlib import Path
import subprocess
STAGE=Path('/tmp/successor_impulse_origin_20261010')


def main():
    raw=(STAGE/'successor_fresh_six_cohort_20261012_v1.json').read_bytes();cohort=json.loads(raw)
    script=(STAGE/'tools/audit_successor_fresh_algo_child.py').read_bytes()
    done=subprocess.run(['docker','exec','-i','-w','/srv/ai-server/trading','ix-trading-v4-manager-1','python','-'],
        input=script+b'\nmain('+repr(cohort).encode()+b')\n',stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=120)
    if done.returncode!=0:raise RuntimeError('readonly_child_exit_'+str(done.returncode))
    if len(done.stdout)>1024**2:raise ValueError('output_bound')
    r=json.loads(done.stdout);r.update(cohort_sha256=hashlib.sha256(raw).hexdigest(),child_sha256=hashlib.sha256(script).hexdigest())
    with (STAGE/'successor_fresh_algo_audit_20261012_v1.json').open('x',encoding='utf-8') as out:json.dump(r,out,sort_keys=True,indent=2)
    print(json.dumps(dict(signed_demo_gets=r['signed_demo_gets'],rows=[dict(symbol=x['symbol'],ok=x['ok'],owned=x.get('exact_owned_child'),
        trigger_time=(x.get('algo') or {}).get('triggerTime'),trigger_price=(x.get('algo') or {}).get('triggerPrice'),
        status=(x.get('algo') or {}).get('algoStatus')) for x in r['rows']])))


if __name__=='__main__':main()
