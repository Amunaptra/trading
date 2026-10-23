"""All unselected two-turn births, fixed 2R/120m touch diagnostic; not fills."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib,json
from pathlib import Path
from research_lab.cpc_successor_v1 import impulse_origin_v3 as m
from tools.analyze_successor_motif_payoff import validate_history,follow


def birth_plan(leg,history,index):
    r=history[index];sign=D(1 if leg.side=='long' else -1);entry=D(str(r['close']))
    if index<2 or leg.first_cross!=r['close_time']:raise ValueError('birth_clock_or_history')
    stop=(min if leg.side=='long' else max)(D(str(b['low' if leg.side=='long' else 'high']))
                                           for b in history[index-2:index+1])
    risk=sign*(entry-stop)
    if risk<=0:raise ValueError('birth_risk_invalid')
    return dict(event_id=leg.identity,side=leg.side,signal_close=r['close_time'],
        received_at_ms=r['received_at_ms'],reference=str(entry),stop=str(stop),
        risk=str(risk),target=str(entry+sign*2*risk),invalidated_before_signal=False,
        source_receipt_origin=r['receipt_origin'],origin_pivot=leg.origin.pivot_at,
        geometry='THREE_BAR_CONTROL_2R_120M')


def analyze(archive):
    rows=[];unknown=[]
    for symbol,history in sorted(archive['histories'].items()):
        try:validate_history(symbol,history,archive['saved_at_ms'])
        except (ValueError,KeyError,TypeError) as exc:
            unknown.append(dict(symbol=symbol,reason=str(exc)));continue
        state=m.create(symbol)
        for i,r in enumerate(history):
            state=m.advance(state,r,as_of_ms=r['received_at_ms'])
            for side in ('long','short'):
                leg=getattr(state,side)
                if leg and leg.first_cross==r['close_time']:
                    rows.append(dict(symbol=symbol,**follow(birth_plan(leg,history,i),history[i+1:])))
    groups=[]
    for side in ('all','long','short'):
        chosen=[r for r in rows if side=='all' or r['side']==side]
        resolved=[r for r in chosen if r['ideal_gross_r'] is not None]
        groups.append(dict(side=side,n=len(chosen),states=dict(Counter(r['state'] for r in chosen)),
            resolved=len(resolved),ideal_mean_r=str(sum((D(r['ideal_gross_r']) for r in resolved),D(0))/len(resolved)) if resolved else None,
            stress_10bp_mean_r=str(sum((D(r['stress_10bp_r']) for r in resolved),D(0))/len(resolved)) if resolved else None))
    return dict(rows=rows,groups=groups,unknown=unknown,symbols=len(archive['histories']),
        receipts=sum(map(len,archive['histories'].values())),economic_validation=False,
        runtime_authority='NONE',execution_authority='NONE',financial_writes=0,exchange_requests=0,
        threshold_search=False,unknown_pre_prefix_history=True,
        scope='WINDOW_TWO_TURN_BIRTH_TOUCH_NOT_NATIVE_ADMISSION_OR_FILLS_OR_NET_PORTFOLIO_PNL')


def main():
    p=argparse.ArgumentParser()
    for name in ('archive','proof','contract','output'):p.add_argument(name,type=Path)
    a=p.parse_args()
    if a.archive.stat().st_size>96*1024**2:raise ValueError('cold_bound')
    raw=a.archive.read_bytes();archive=json.loads(raw);proof=json.loads(a.proof.read_bytes())
    sha=lambda raw:hashlib.sha256(raw).hexdigest()
    if (not proof['archive_reconstruction_verified'] or proof['archive_file_sha256']!=sha(raw)
            or archive['unavailable'] or not archive['proof']['terminal_head_verified']):
        raise ValueError('verified_archive_required')
    result=analyze(archive);result['source_hashes']=dict(archive=sha(raw),proof=sha(a.proof.read_bytes()),
        contract=sha(a.contract.read_bytes()),observer=sha(Path(m.__file__).read_bytes()),
        runner=sha(Path(__file__).read_bytes()))
    with a.output.open('x',encoding='utf-8') as stream:json.dump(result,stream,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'}))


if __name__=='__main__':main()
