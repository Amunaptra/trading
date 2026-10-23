"""Full stored-public-bar measurement replay, not raw journal/new MARK acquisition."""
import argparse
import hashlib
import json
from pathlib import Path
from tools.analyze_successor_fresh_public_path import measure


def main():
    p=argparse.ArgumentParser()
    for k in ('result','snapshot','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();raw=a.result.read_bytes();result=json.loads(raw);snapshot=json.loads(a.snapshot.read_bytes())
    owners=snapshot['new_owners'];canonical={r['successor_candidate_id']:r for r in snapshot['new_rows']}
    checked=[]
    for r in result['rows']:
        if r['state']!='MEASURED':raise ValueError('all_six_measured_required')
        cid=r['candidate'];obs={int(k):v for k,v in r['public_bar_variants'].items()}
        actual=measure(canonical[cid],owners[cid],obs)
        if actual!=r:raise ValueError('full_measurement_mismatch')
        checked.append(cid)
    if len(checked)!=6 or len(set(checked))!=6:raise ValueError('six_unique')
    proof=dict(full_saved_bar_replay='PASS',cases=checked,result_sha256=hashlib.sha256(raw).hexdigest(),
        raw_journal_independent_replay=False,demo_mark_paths_verified=False,runtime_authority='NONE')
    with a.output.open('x',encoding='utf-8') as out:json.dump(proof,out,sort_keys=True,indent=2)
    print(json.dumps(proof))


if __name__=='__main__':main()
