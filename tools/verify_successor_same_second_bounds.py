"""Independent endpoint-price enumeration, no imports from analysis helpers."""
import argparse
from decimal import Decimal as D
import hashlib
from itertools import product
import json
from pathlib import Path


def main():
    p=argparse.ArgumentParser()
    for n in ('observations','snapshot','cohort','result','output'):
        p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args();raw={k:getattr(a,k).read_bytes() for k in ('observations','snapshot','cohort','result')}
    data={k:json.loads(v) for k,v in raw.items()}
    endpoints={(r['symbol'],r['second_ms']):r for r in data['observations']['rows']}
    outputs={r['candidate']:r for r in data['result']['rows']}
    if len(endpoints)!=56 or len(outputs)!=28:
        raise ValueError('whole56_endpoints_28cases')
    known=unknown=0
    for r in data['cohort']['rows']:
        cid=r['candidate'];owner=data['snapshot']['new_owners'][cid];row=outputs[cid]
        orders=[owner['entry_order'],*owner['exit_progress']['exit_orders']]
        choices=[];missing=False
        for order in orders:
            t=int(order['updateTime'])//1000*1000;e=endpoints[r['symbol'],t];trades=e['trades']
            if not 0<len(trades)<1000:
                missing=True;continue
            if any(not t<=v['T']<=t+999 for v in trades):
                raise ValueError('timestamp_bucket')
            prices=[D(v['p']) for v in trades];choices.append([min(prices),max(prices)])
        if missing:
            if row['quality']!='UNKNOWN_ENDPOINT_PRICE' or row['public_gross_lower'] is not None or row['public_gross_upper'] is not None:
                raise ValueError('unknown_not_preserved')
            unknown+=1;continue
        if len(choices)>9:
            raise ValueError('bounded_enumeration')
        values=[]
        for vector in product(*choices):
            cash=sum((D(order['executedQty'])*price for order,price in zip(orders[1:],vector[1:])),D(0))-D(r['qty'])*vector[0]
            values.append(cash if r['side']=='long' else -cash)
        if row['quality']!='OBSERVED_PRICE_BOUNDS' or min(values)!=D(row['public_gross_lower']) or max(values)!=D(row['public_gross_upper']):
            raise ValueError('independent_bound_mismatch')
        if min(values)-D(r['commission'])!=D(row['same_demo_fee_lower_NOT_PUBLIC_PNL']) or max(values)-D(r['commission'])!=D(row['same_demo_fee_upper_NOT_PUBLIC_PNL']):
            raise ValueError('same_fee_mismatch')
        known+=1
    if known+unknown!=28:
        raise ValueError('all28_retained')
    result=dict(known=known,unknown=unknown,independent_endpoint_enumeration=True,
                input_sha256={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()},
                implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                economic_or_fill_proof=False,runtime_changes=0,financial_writes=0)
    with a.output.open('x') as stream:
        json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps(result))


if __name__=='__main__':
    main()
