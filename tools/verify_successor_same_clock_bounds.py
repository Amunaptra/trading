"""Enumerate endpoint cash combinations independently; imports no analyzer."""
import argparse
from decimal import Decimal as D
import hashlib
from itertools import product
import json
from pathlib import Path


def main():
    parser=argparse.ArgumentParser()
    for name in ('observations','snapshot','cohort','result','output'):
        parser.add_argument('--'+name,type=Path,required=True)
    a=parser.parse_args();raw={k:getattr(a,k).read_bytes() for k in ('observations','snapshot','cohort','result')}
    data={k:json.loads(v) for k,v in raw.items()};price={r['candidate']:r for r in data['observations']['rows']}
    actual={r['candidate']:r for r in data['result']['rows']};checked=0
    for row in data['cohort']['rows']:
        cid=row['candidate'];owner=data['snapshot']['new_owners'][cid]
        bars={b[0]:b for b in price[cid]['bars']}
        entry=bars[int(owner['entry_order']['updateTime'])//60000*60000]
        exits=owner['exit_progress']['exit_orders']
        if len(exits)>8:
            raise ValueError('bounded_endpoint_enumeration')
        quantities=[D(e['executedQty']) for e in exits]
        choices=[[D(entry[2]),D(entry[3])]]
        for e in exits:
            b=bars[int(e['updateTime'])//60000*60000];choices.append([D(b[2]),D(b[3])])
        possibilities=[]
        for p in product(*choices):
            proceeds=sum((q*pr for q,pr in zip(quantities,p[1:])),D(0))
            gross=proceeds-D(row['qty'])*p[0]
            possibilities.append(gross if row['side']=='long' else -gross)
        r=actual[cid]
        if min(possibilities)!=D(r['public_gross_outer_lower']) or max(possibilities)!=D(r['public_gross_outer_upper']):
            raise ValueError('independent_bounds_disagreement')
        if D(r['same_demo_fee_lower_NOT_PUBLIC_PNL'])!=min(possibilities)-D(row['commission']):
            raise ValueError('same_fee_lower')
        if D(r['same_demo_fee_upper_NOT_PUBLIC_PNL'])!=max(possibilities)-D(row['commission']):
            raise ValueError('same_fee_upper')
        checked+=1
    if checked!=28 or len(actual)!=28:
        raise ValueError('whole28_required')
    output=dict(checked=checked,all_endpoint_combinations_match=True,independent_of_analyzer_helpers=True,
                input_sha256={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()},
                implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                feasible_counterfactual=False,runtime_changes=0,financial_writes=0)
    with a.output.open('x') as stream:
        json.dump(output,stream,sort_keys=True,indent=2)
    print(json.dumps(output))


if __name__=='__main__':
    main()
