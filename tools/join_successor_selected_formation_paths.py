"""Match completed causal formation cells to unchanged public path cells."""
import argparse,hashlib,json
from collections import Counter
from decimal import Decimal as D
from pathlib import Path
from statistics import mean

def key(c):return (c['close_time'],c['side'],c['route'],json.dumps(c['versions'],sort_keys=True))

def join(formation,roles):
    paths={}
    for block in roles['paired']:
        if block['field']!='structural':continue
        for original in block['cells']:
            c=dict(original,route=block['route']);k=key(c)
            if k in paths:raise ValueError('duplicate_original_path_cell')
            paths[k]=c
    output=[]
    for block in formation['contrasts']:
        cells=[];missing=0
        for c in block['cells']:
            p=paths.get(key(c))
            if p is None:missing+=1;continue
            if c['selected_count']!=p['selected']['denominator'] or c['waiting_count']!=p['waiting']['denominator']:
                raise ValueError('changed_original_cell_membership')
            cells.append(dict(c,selected_future_mean=p['selected']['mean'],waiting_future_mean=p['waiting']['mean'],future_difference=p['mean_difference']))
        groups=[]
        for side,route in sorted({(c['side'],c['route']) for c in cells}):
            sub=[c for c in cells if (c['side'],c['route'])==(side,route)]
            fields=('selected_mean','waiting_mean','difference','selected_future_mean','waiting_future_mean','future_difference')
            groups.append(dict(side=side,route=route,cells=len(sub),means={f:str(mean(D(c[f]) for c in sub)) for f in fields}))
        output.append(dict(feature=block['feature'],formation_cells_without_complete_path=missing,cells=cells,groups=groups))
    return output

def main():
    p=argparse.ArgumentParser()
    for k in ('formation','roles','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();parents={}
    if a.output.exists():raise ValueError('immutable_output_exists')
    pins={'formation':'d904bbee96f4bb73ce412e5f1c891a19ea00aaf203ed0671d606d01647722689','roles':'1e72df4afeb8daf7da6dfc89b3e11bc32aabd5a586c1297a594022f2e4112741'}
    for k,h in pins.items():
        raw=getattr(a,k).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=h:raise ValueError('pinned_'+k)
        parents[k]=json.loads(raw)
    result=dict(schema='SuccessorFormationPathSameCellsV1',runtime_authority='NONE',economic_cure='OPEN',parents=pins,contrasts=join(parents['formation'],parents['roles']))
    with a.output.open('x',encoding='utf-8',newline='\n') as f:json.dump(result,f,indent=2,sort_keys=True)
    print(json.dumps([dict(feature=c['feature'],omitted=c['formation_cells_without_complete_path'],groups=c['groups']) for c in result['contrasts']]))

if __name__=='__main__':main()
