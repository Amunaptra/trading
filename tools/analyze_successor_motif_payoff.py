"""All-window motif geometry attribution, not fills or a trading policy."""
import argparse
from collections import Counter,defaultdict
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from research_lab.cpc_successor_v1 import formation_motif_v3 as m

MODES=('THREE_BAR_CONTROL','LATEST_OPPOSING_TURN','OUTER_FORMATION_BOUNDARY')


def validate_history(symbol,rows,saved):
    last=None;last_received=None
    for r in rows:
        b=m.Bar.parse(r)
        if (r.get('symbol')!=symbol or r.get('timeframe')!='5m' or
            r.get('market_environment')!='binance_usdm_public' or r.get('closed') is not True or
            r.get('open_time')!=b.close_time-m.FIVE+1 or
            r.get('receipt_origin') not in ('LIVE_WS_CLOSED_EVENT','REST_BOOTSTRAP_OBSERVED_NOW_NOT_HISTORICAL_RECEIPT') or
            type(r.get('received_at_ms')) is not int or not b.close_time<r['received_at_ms']<=saved):
            raise ValueError('invalid_public_closed_receipt')
        if last is not None and b.close_time-last!=m.FIVE:raise ValueError('history_gap_or_duplicate')
        if last_received is not None and r['received_at_ms']<last_received:raise ValueError('nonmonotone_receipt_arrivals')
        last=b.close_time;last_received=r['received_at_ms']


def plan(state,history,index,mode):
    f=state.active;r=history[index];side=f.side
    if f.first_cross!=r['close_time'] or state.event!='FIRST_CLOSED_FORMATION_CROSS':raise ValueError('first_cross_required')
    if mode not in MODES:raise ValueError('unknown_geometry')
    sign=D(1 if side=='long' else -1);entry=D(str(r['close']))
    kind='LOW' if side=='long' else 'HIGH';turns=[t for t in f.turns if t.kind==kind]
    chosen=turns[-1] if mode=='LATEST_OPPOSING_TURN' else (min(turns,key=lambda t:t.price) if side=='long' else max(turns,key=lambda t:t.price))
    if mode=='THREE_BAR_CONTROL':
        stop=(min if side=='long' else max)(D(str(b['low' if side=='long' else 'high'])) for b in history[index-2:index+1])
    else:stop=D(str(chosen.price))
    risk=sign*(entry-stop)
    if risk<=0:raise ValueError('invalid_risk_geometry')
    invalid=False
    if mode!='THREE_BAR_CONTROL':
        invalid=any((D(str(b['low']))<=stop if side=='long' else D(str(b['high']))>=stop)
                    for b in history[:index] if b['close_time']>chosen.confirmed_at)
    return dict(event_id=f.setup_id,side=side,archetype=f.archetype,geometry=mode,
        signal_close=r['close_time'],received_at_ms=r['received_at_ms'],reference=str(entry),stop=str(stop),
        target=str(entry+sign*2*risk),risk=str(risk),risk_bp=str(risk/entry*10000),
        invalidated_before_signal=invalid,source_receipt_origin=r['receipt_origin'])


def follow(p,future):
    result=dict(p,state='NO_TOUCH',observed_bars=0,ideal_gross_r=None,stress_10bp_r=None)
    if p['invalidated_before_signal']:
        result['state']='GEOMETRY_INVALIDATED_BEFORE_SIGNAL';return result
    side=p['side'];stop=D(p['stop']);target=D(p['target']);expected=p['signal_close']+m.FIVE
    end=p['signal_close']+120*60_000
    for r in future:
        if expected>end:break
        if r['close_time']!=expected:raise ValueError('forward_gap_or_duplicate')
        expected+=m.FIVE;result['observed_bars']+=1
        op,hi,lo=(D(str(r[k])) for k in ('open','high','low'))
        sl=lo<=stop if side=='long' else hi>=stop;tp=hi>=target if side=='long' else lo<=target
        if not(sl or tp):continue
        gap=(op<=stop or op>=target) if side=='long' else (op>=stop or op<=target)
        state=('PRE_VISIBLE_TOUCH_AMBIGUOUS' if r['open_time']<p['received_at_ms'] else
               'GAP_TOUCH_NOT_FILL' if gap else 'SAME_BAR_BOTH_AMBIGUOUS' if sl and tp else
               'STOP_FIRST' if sl else 'TARGET_FIRST')
        result.update(state=state,touch_close=r['close_time'])
        if state in ('STOP_FIRST','TARGET_FIRST'):
            gross=D(-1 if sl else 2);stress=gross-D('0.001')*D(p['reference'])/D(p['risk'])
            result.update(ideal_gross_r=str(gross),stress_10bp_r=str(stress))
        return result
    if result['observed_bars']<24:result['state']='RIGHT_CENSORED'
    return result


def analyze(archive):
    rows=[];events=[];unknown=[]
    for symbol,history in sorted(archive['histories'].items()):
        try:validate_history(symbol,history,archive['saved_at_ms'])
        except (ValueError,KeyError,TypeError) as exc:
            unknown.append(dict(symbol=symbol,reason=str(exc)));continue
        s=m.create(symbol)
        for i,r in enumerate(history):
            s=m.advance(s,r,as_of_ms=r['received_at_ms'])
            if s.event!='FIRST_CLOSED_FORMATION_CROSS':continue
            event=dict(symbol=symbol,event_id=s.active.setup_id,formation=m.evidence(s)['formation'],
                       source_first_close=history[0]['close_time'],signal_close=r['close_time'])
            events.append(event)
            for mode in MODES:rows.append(dict(symbol=symbol,**follow(plan(s,history,i,mode),history[i+1:])))
    groups=[]
    for mode in MODES:
        for side in ('all','long','short'):
            chosen=[r for r in rows if r['geometry']==mode and (side=='all' or r['side']==side)]
            resolved=[r for r in chosen if r['ideal_gross_r'] is not None]
            groups.append(dict(geometry=mode,side=side,n=len(chosen),states=dict(Counter(r['state'] for r in chosen)),
                resolved=len(resolved),ideal_mean_r=str(sum((D(r['ideal_gross_r']) for r in resolved),D(0))/len(resolved)) if resolved else None,
                stress_10bp_mean_r=str(sum((D(r['stress_10bp_r']) for r in resolved),D(0))/len(resolved)) if resolved else None))
    paired=[]
    for left,right in ((MODES[0],MODES[1]),(MODES[0],MODES[2]),(MODES[1],MODES[2])):
        index=defaultdict(dict)
        for r in rows:index[r['event_id']][r['geometry']]=r
        common=[v for v in index.values() if v[left]['ideal_gross_r'] is not None and v[right]['ideal_gross_r'] is not None]
        paired.append(dict(left=left,right=right,common_resolved=len(common),
            transitions=dict(Counter(v[left]['state']+'->'+v[right]['state'] for v in common))))
    return dict(events=events,rows=rows,unknown=unknown,groups=groups,paired=paired,
                symbols=len(archive['histories']),receipts=sum(map(len,archive['histories'].values())),
                unique_first_crosses=len(events),financial_writes=0,exchange_requests=0,economic_validation=False,
                runtime_authority='NONE',execution_authority='NONE',threshold_search=False,
                scope='WINDOW_OWNED_MOTIF_PUBLIC_PRICE_TOUCH_NOT_GLOBAL_IDENTITY_OR_FILLS_OR_PORTFOLIO_PNL')


def main():
    parser=argparse.ArgumentParser()
    for name in ('archive','proof','contract','output'):parser.add_argument(name,type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('new_output_required')
    if args.archive.stat().st_size>96*1024**2:raise ValueError('source_bound')
    raw=args.archive.read_bytes();archive=json.loads(raw);proof=json.loads(args.proof.read_bytes())
    sha=lambda raw:hashlib.sha256(raw).hexdigest()
    if (proof.get('archive_reconstruction_verified') is not True or proof['archive_file_sha256']!=sha(raw)
        or archive['unavailable'] or archive['proof'].get('terminal_head_verified') is not True):
        raise ValueError('verified_archive_required')
    result=analyze(archive);result['source_hashes']=dict(archive=sha(raw),proof=sha(args.proof.read_bytes()),
        contract=sha(args.contract.read_bytes()),observer=sha(Path(m.__file__).read_bytes()),runner=sha(Path(__file__).read_bytes()))
    with args.output.open('x',encoding='utf-8') as out:json.dump(result,out,indent=2,allow_nan=False)
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','events')}))


if __name__=='__main__':main()
