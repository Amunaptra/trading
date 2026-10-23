"""Read-only child in existing V4 network context, artifact to cold host stage."""
import hashlib
import json
from pathlib import Path
import subprocess

STAGE=Path('/tmp/successor_impulse_origin_20261010')


def main():
    source=STAGE/'successor_fresh_six_cohort_20261012_v1.json';raw=source.read_bytes();cohort=json.loads(raw)
    script=(STAGE/'tools/collect_successor_fresh_mark_child.py').read_bytes()
    code=script+b'\nmain('+repr(cohort).encode()+b')\n'
    done=subprocess.run(['docker','exec','-i','-w','/srv/ai-server/trading','ix-trading-v4-manager-1','python','-'],
        input=code,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=90)
    if done.returncode!=0:raise RuntimeError('anonymous_child_exit_'+str(done.returncode))
    if len(done.stdout)>1024**2:raise ValueError('output_bound')
    result=json.loads(done.stdout)
    result.update(cohort_sha256=hashlib.sha256(raw).hexdigest(),child_sha256=hashlib.sha256(script).hexdigest(),
        prior_host_attempt='DNS_TIMEOUT_BEFORE_ANY_HTTP_RESPONSE_NO_ARTIFACT')
    target=STAGE/'successor_fresh_demo_mark_20261012_v1.json'
    with target.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps(dict(captured_at=result['captured_at'],attempted_demo_gets=result['attempted_demo_gets'],
        rows=[{k:v for k,v in r.items() if k not in ('bars','params')} for r in result['rows']])))


if __name__=='__main__':main()
