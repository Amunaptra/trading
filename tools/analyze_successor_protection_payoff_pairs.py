"""Paired gross payoff attribution on sealed existing Demo paths; never orders."""
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from decimal import Decimal as D
from pathlib import Path


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def measure(mark, path, geometry):
    result={k:mark[k] for k in ('candidate','symbol','side','outcome')}
    if geometry is None or path is None:
        return dict(result,state='UNKNOWN_ORIGINAL_PROTECTION_OWNER',actual_gross_r=None,
                    initial_hold_ideal_r=None,paired_delta_r=None)
    for source in (path,geometry):
        if any(source[k]!=mark[k] for k in result):
            raise ValueError('owner_identity_conflict')
    if path['horizon_minutes']!=120:
        raise ValueError('wrong_horizon')
    state=path['state']; ideal=None
    if state in ('STOP_FIRST','TARGET_FIRST'):
        touched=[b for b in mark['bars'] if b['open_time']==path['touch_open_ms']]
        if len(touched)!=1:
            raise ValueError('touch_bar_missing_or_duplicate')
        b=touched[0];side=mark['side'];op=D(str(b['open']))
        stop=D(geometry['emitted_stop']);target=D(geometry['emitted_target'])
        if (side=='long' and (op<=stop or op>=target)) or (side=='short' and (op>=stop or op<=target)):
            state='GAP_TOUCH_NOT_FILL'
        else:
            sign=D(1 if side=='long' else -1)
            entry=D(geometry['filled_entry']);risk=sign*(entry-D(geometry['raw_stop']))
            if risk<=0:
                raise ValueError('invalid_original_risk')
            ideal=sign*((stop if state=='STOP_FIRST' else target)-entry)/risk
    actual=D(geometry['gross_exit_r'])
    return dict(result,state=state,actual_gross_r=str(actual),
                initial_hold_ideal_r=str(ideal) if ideal is not None else None,
                paired_delta_r=str(ideal-actual) if ideal is not None else None,
                touch_after_actual_exit=path.get('touch_after_actual_exit'))


def summarize(rows):
    groups=defaultdict(list)
    for row in rows:
        for scope,label in (('overall','ALL'),('outcome',row['outcome']),('symbol',row['symbol'])):
            groups[(scope,label,row['side'])].append(row)
    result=[]
    for k,rs in sorted(groups.items()):
        paired=[r for r in rs if r['paired_delta_r'] is not None]
        total=lambda field:str(sum((D(r[field]) for r in paired),D(0)))
        result.append(dict(scope=k[0],label=k[1],side=k[2],full_denominator=len(rs),
            states=dict(Counter(r['state'] for r in rs)),paired_resolved=len(paired),
            actual_paired_gross_r=total('actual_gross_r'),initial_hold_paired_ideal_r=total('initial_hold_ideal_r'),
            paired_delta_r=total('paired_delta_r')))
    return result


def analyze(mark,paths,geometries):
    originals={r['candidate']:r for r in mark['rows']}
    geometry={r['candidate']:r for r in geometries['rows']}
    path={r['candidate']:r for r in paths['rows'] if r['horizon_minutes']==120}
    if len(originals)!=len(mark['rows']) or len(geometry)!=len(geometries['rows']):
        raise ValueError('duplicate_owner')
    if len(path)!=sum(r['horizon_minutes']==120 for r in paths['rows']):
        raise ValueError('duplicate_path')
    if not set(path)<=set(originals) or not set(geometry)<=set(originals) or set(path)!=set(geometry):
        raise ValueError('source_population_conflict')
    rows=[measure(m,path.get(cid),geometry.get(cid)) for cid,m in originals.items()]
    return dict(rows=rows,groups=summarize(rows),source_denominator=len(rows),
        financial_writes=0,exchange_requests=0,threshold_search=False,economic_validation=False,
        actual_gross_vs_ideal_barrier=True,counterfactual_fills=False,portfolio_simulated=False,
        net_fees_simulated=False,policy_changed=False)


def main():
    p=argparse.ArgumentParser()
    for name in ('mark','paths','geometries','contract','output'):
        p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():raise ValueError('immutable_output_exists')
    data=[]
    for file in (a.mark,a.paths,a.geometries):
        if file.stat().st_size>32*1024**2:raise ValueError('cold_input_bound')
        data.append(json.loads(file.read_bytes()))
    if data[1]['source_sha256']!=[sha(a.mark),sha(a.geometries)]:
        raise ValueError('published_path_hash_conflict')
    if len(data[0]['rows'])!=100:raise ValueError('full_original_cohort_required')
    result=analyze(*data)
    result['source_sha256']=[sha(x) for x in (a.mark,a.paths,a.geometries)]
    result['contract_sha256']=sha(a.contract);result['implementation_sha256']=sha(Path(__file__))
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps(dict(denominator=len(result['rows']),sha256=sha(a.output),
        groups=[g for g in result['groups'] if g['scope'] in ('overall','outcome')]),indent=2))


if __name__=='__main__':main()
