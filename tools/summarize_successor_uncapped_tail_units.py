"""Unit-aware readback of a pinned diagnostic; no new experiment."""
import argparse
from decimal import Decimal as D
import json
from pathlib import Path
from tools.analyze_successor_historical_price_layer import sha

PARENT_SHA='3f55a0f37cb438040d6ddb57cf9dc90798499d548bd6ca5f9052a2f08990b879'


def summarize_units(rows,side,policy):
    paired=[r for r in rows if r['side']==side and r['capped']['r'] is not None and r['uncapped']['r'] is not None]
    values=[]
    for row in paired:
        entry,stop=D(str(row['reference'])),D(str(row['stop']))
        fraction=D(row[policy]['r'])*abs(entry-stop)/entry
        values.append((fraction,row))
    values.sort(key=lambda x:x[0],reverse=True)
    total=sum((v for v,_ in values),D(0));top=sum((v for v,_ in values[:10]),D(0))
    return dict(side=side,policy=policy,common_known=len(values),sum_gross_return_fraction=str(total),
                mean_gross_return_fraction=str(total/len(values)) if values else None,
                mean_gross_basis_points=str(total/len(values)*10000) if values else None,
                top10_sum_gross_return_fraction=str(top),sum_without_top10_gross_fraction=str(total-top),
                top10=[dict(symbol=r['symbol'],signal_close_time=r['signal_close_time'],
                            entry=r['reference'],stop=r['stop'],return_fraction=str(v)) for v,r in values[:10]])


def main():
    p=argparse.ArgumentParser();p.add_argument('--input',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if sha(a.input)!=PARENT_SHA:raise ValueError('parent_hash')
    parent=json.loads(a.input.read_bytes())
    rows=parent['rows']
    if len(rows)!=6401 or len({(r['symbol'],r['side'],r['decision_time']) for r in rows})!=6401:raise ValueError('population')
    result=dict(parent_sha256=PARENT_SHA,implementation_sha256=sha(Path(__file__)),
                groups=[summarize_units(rows,s,p) for s in ('long','short') for p in ('capped','uncapped')],
                fee_assumption=None,independent_observations=False,portfolio_simulated=False,
                interpretation='IDEAL_FRACTIONAL_RETURNS_NOT_NET_EXPECTANCY',exchange_requests=0,financial_writes=0)
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps(dict(sha256=sha(a.output),groups=[{k:v for k,v in g.items() if k!='top10'} for g in result['groups']])))


if __name__=='__main__':main()
