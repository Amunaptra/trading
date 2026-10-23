"""All independent hourly proposals on pinned1m tape, cold and request-free."""
import argparse
from decimal import Decimal as D
import json
from pathlib import Path
from tools.analyze_successor_minute_timing import load,aggregate,path
from tools.download_successor_minute_archives import SYMBOLS,sha
from research_lab.cpc_successor_v1.context_expectancy_v1 import proposal,trailing_state


def build_symbol(root,symbol,download):
    minute,proof=load(root,symbol,download);five=aggregate(minute,5);hours=aggregate(minute,60)
    states=trailing_state(five);quotes=[D(0)]
    for b in hours:quotes.append(quotes[-1]+b['quote_volume'])
    rows=[]
    for j in range(1599,len(hours)):
        fi=(j+1)*12-1;mi=(j+1)*60-1
        quote=quotes[j+1]-quotes[j-23]
        for side in ('long','short'):
            p=proposal(five,states,fi,side)
            row=dict(symbol=symbol,side=side,signal_close=hours[j]['close_time'],
                operational_liquidity_eligible=quote>=D(10000000),proposal_status=p['status'])
            if p['status']=='PROPOSAL':
                sign=D(1 if side=='long' else -1);entry=minute[mi].close;stop=D(str(p['stop']))
                risk=sign*(entry-stop)
                if risk<=0:raise ValueError('decimal_risk_disagreement')
                plan=dict(entry=str(entry),stop=str(stop),risk=str(risk),target=str(entry+sign*2*risk),
                    side=side,index=mi,signal_close=hours[j]['close_time'])
                outcome=path(plan,minute);risk_bp=float(risk/entry*10000)
                gross=outcome['gross_bp']
                row.update(features=p['features'],plan=plan,path=outcome,risk_bp=risk_bp,
                    realized_gross_r=gross/risk_bp if gross is not None else None,
                    realized_stress_r=outcome['stress_bp']/risk_bp if gross is not None else None)
            else:row['reason']=p['reason']
            rows.append(row)
        if j%2000==0:print(json.dumps(dict(symbol=symbol,hour_index=j)),flush=True)
    return dict(symbol=symbol,rows=rows,archive_proof=proof,runtime_authority='NONE')


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True)
    p.add_argument('--download',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--contract',type=Path,required=True);a=p.parse_args()
    if a.root.resolve()!=Path('/mnt/SlotEng/Project/trading') or a.output.resolve().parent!=Path('/tmp/successor_impulse_origin_20261010'):
        raise ValueError('cold_paths')
    if sha(a.download)!='ec1e4f034606dc2900c5b46be3d85f91bf82997da4ed3f2baf2d3a59374c62fa':raise ValueError('download_pin')
    if a.output.exists():raise ValueError('immutable_output_exists')
    download=json.loads(a.download.read_bytes());a.output.mkdir();files=[]
    for symbol in SYMBOLS:
        result=build_symbol(a.root,symbol,download);target=a.output/(symbol+'.json')
        with target.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,separators=(',',':'))
        files.append(dict(symbol=symbol,sha256=sha(target),arms=len(result['rows'])))
        print(json.dumps(dict(completed_symbol=symbol,arms=len(result['rows']))),flush=True)
    from research_lab.cpc_successor_v1 import context_expectancy_v1
    manifest=dict(files=files,complete=True,contract_sha256=sha(a.contract),implementation_sha256=sha(Path(__file__)),
        source_sha256=sha(Path(context_expectancy_v1.__file__)),download_sha256=sha(a.download),
        runtime_authority='NONE',economic_validation=False,exchange_requests=0,financial_writes=0)
    with (a.output/'manifest.json').open('x',encoding='utf-8') as out:json.dump(manifest,out,sort_keys=True,indent=2)
    print(json.dumps(manifest))


if __name__=='__main__':main()
