"""All-cohort stored fill versus contemporaneous MARK-envelope attribution."""
import argparse,hashlib,json
from collections import Counter,defaultdict
from decimal import Decimal as D
from pathlib import Path


def measure(mark,geometry):
    out={k:mark[k] for k in ('candidate','symbol','side','outcome')}
    if geometry is None:return dict(out,state='UNKNOWN_OWNER',outside_distance_r=None)
    if any(mark[k]!=geometry[k] for k in out):raise ValueError('owner_identity_conflict')
    if not mark.get('ok') or not mark.get('complete_grid'):return dict(out,state='UNKNOWN_MARK_GRID',outside_distance_r=None)
    bars=[b for b in mark['bars'] if b['open_time']<=mark['exit_ms']<=b['close_time']]
    if len(bars)!=1:raise ValueError('exit_bar_missing_or_duplicate')
    b=bars[0];low,high,fill=D(str(b['low'])),D(str(b['high'])),D(geometry['exit_price'])
    sign=D(1 if mark['side']=='long' else -1)
    risk=sign*(D(geometry['filled_entry'])-D(geometry['raw_stop']))
    if not (D(0)<low<=high and fill>D(0) and risk>D(0)):raise ValueError('price_or_risk_invalid')
    if low<=fill<=high:state='INSIDE_MARK_ENVELOPE';distance=D(0)
    else:
        edge=low if fill<low else high; signed=sign*(fill-edge)
        state='ADVERSE_OUTSIDE_MARK_ENVELOPE' if signed<0 else 'FAVORABLE_OUTSIDE_MARK_ENVELOPE'
        distance=abs(fill-edge)/risk
    return dict(out,state=state,outside_distance_r=str(distance),actual_exit=str(fill),
        mark_low=str(low),mark_high=str(high),mark_open_time=b['open_time'],mark_close_time=b['close_time'],
        interval_ms=mark['interval_ms'],exit_ms=mark['exit_ms'],
        risk_basis='ACTUAL_ENTRY_TO_ORIGINAL_UNROUNDED_STOP',
        observation_role='MARK_ENVELOPE_NOT_CONTRACT_QUOTE_OR_EXECUTABLE_DEPTH')


def analyze(mark,geometry):
    index={r['candidate']:r for r in geometry['rows']}
    if len(index)!=len(geometry['rows']) or len({r['candidate'] for r in mark['rows']})!=len(mark['rows']):raise ValueError('duplicate_owner')
    if not set(index)<={r['candidate'] for r in mark['rows']}:raise ValueError('foreign_owner')
    rows=[measure(r,index.get(r['candidate'])) for r in mark['rows']];groups=defaultdict(list)
    for row in rows:
        for scope,label in (('overall','ALL'),('outcome',row['outcome']),('symbol',row['symbol'])):
            groups[(scope,label,row['side'])].append(row)
    return dict(rows=rows,groups=[dict(scope=k[0],label=k[1],side=k[2],denominator=len(rs),
        states=dict(Counter(r['state'] for r in rs))) for k,rs in sorted(groups.items())],source_denominator=len(rows),
        exchange_requests=0,financial_writes=0,threshold_search=False,economic_validation=False,
        synchronized_contract_quotes=False,policy_changed=False)


def main():
    p=argparse.ArgumentParser()
    for n in ('mark','geometry','contract','output'):p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args();sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
    if a.output.exists():raise ValueError('immutable_output_exists')
    if any(f.stat().st_size>32*1024**2 for f in (a.mark,a.geometry)):raise ValueError('input_bound')
    mark=json.loads(a.mark.read_bytes());geometry=json.loads(a.geometry.read_bytes())
    if len(mark['rows'])!=100:raise ValueError('full_original_cohort_required')
    result=analyze(mark,geometry);result.update(source_sha256=[sha(a.mark),sha(a.geometry)],
        contract_sha256=sha(a.contract),implementation_sha256=sha(Path(__file__)))
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps(dict(denominator=len(result['rows']),sha256=sha(a.output),
        groups=[g for g in result['groups'] if g['scope'] in ('overall','outcome')]),indent=2))


if __name__=='__main__':main()
