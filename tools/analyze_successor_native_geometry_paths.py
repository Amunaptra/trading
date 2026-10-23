"""Frozen original native geometry touch paths, never hypothetical fills."""
import argparse,gzip,hashlib,io,json
from collections import Counter,defaultdict
from datetime import datetime,timezone
from decimal import Decimal as D
from pathlib import Path
from tools.read_successor_committed_window import scan
from tools.analyze_successor_selection_paths import INVENTORY_SHA,FIVE

def choose(variants,cutoff):
    eligible=[b for b in variants if b['received_at_ms']<=cutoff]
    if not eligible:raise ValueError('MISSING_FROZEN_OHLC')
    if len({tuple(D(str(b[k])) for k in ('open','high','low','close')) for b in eligible})!=1:
        raise ValueError('CONFLICTING_FROZEN_OHLC')
    return min(eligible,key=lambda b:b['received_at_ms'])

def measure(c,obs):
    p=c['result'];side=c['side'];at=p['signal_close_time'];cutoff=p['as_of_ms'];sign=D(1 if side=='long' else -1)
    if side not in ('long','short') or at!=c['close_time'] or at%FIVE!=FIVE-1 or not at<cutoff<at+FIVE:
        raise ValueError('ORIGINAL_ENTRY_CLOCK')
    ref,sl,tp,risk=(D(str(p[k])) for k in ('signal_reference','stop_price','target_price','risk_distance'))
    if risk<=0 or abs(sign*(ref-sl)-risk)>ref*D('1e-12') or abs(sign*(tp-ref)-2*risk)>ref*D('1e-12'):
        raise ValueError('ORIGINAL_GEOMETRY_IDENTITY')
    prices=obs.get(c['symbol'],{});signal=choose(prices.get(at,[]),cutoff)
    if abs(D(signal['close'])-ref)>ref*D('1e-12'):raise ValueError('ORIGINAL_SIGNAL_REFERENCE')
    outcome='NO_TOUCH';touch=None;observed=0;failure=None
    barrier=D(str(p['barrier_price'])) if p.get('barrier_price') is not None else None
    barrier_touch=None;barrier_return=None
    for t in range(at+FIVE,at+25*FIVE,FIVE):
        try:b=choose(prices.get(t,[]),2**63-1)
        except ValueError as exc:
            failure=str(exc)
            if outcome=='NO_TOUCH':outcome='CENSORED_OR_UNKNOWN'
            break
        observed+=1;op,hi,lo,cl=(D(b[k]) for k in ('open','high','low','close'))
        if barrier is not None:
            reached=hi>=barrier if sign>0 else lo<=barrier
            if barrier_touch is None and reached:barrier_touch=t
            if barrier_touch is not None and barrier_return is None and sign*(cl-barrier)<0:barrier_return=t
        stop=lo<=sl if sign>0 else hi>=sl;target=hi>=tp if sign>0 else lo<=tp
        if outcome!='NO_TOUCH' or not(stop or target):continue
        touch=t
        outcome='PRE_VISIBLE_AMBIGUOUS' if b['open_time']<cutoff else 'SAME_BAR_BOTH_AMBIGUOUS' if stop and target else 'STOP_FIRST' if stop else 'TARGET_FIRST'
    return dict(state=outcome,first_touch_close=touch,observed_bars=observed,
        full_forward_coverage=observed==24,later_missing_reason=failure,
        original_barrier_price=str(barrier) if barrier is not None else None,
        barrier_first_touch_close=barrier_touch,barrier_return_close=barrier_return,
        barrier_timing_role='DESCRIPTIVE_NOT_CAUSAL_RESISTANCE_OR_TRADE_OUTCOME')

def analyze(controls,obs):
    rows=[]
    for c in controls:
        try:path=measure(c,obs)
        except (ValueError,KeyError) as exc:path=dict(state='UNKNOWN',reason=str(exc))
        rows.append(dict(candidate=c['candidate_id'],symbol=c['symbol'],side=c['side'],route=c['result']['route'],
                         close_time=c['close_time'],versions=c['versions'],status=c['result']['status'],
                         original_geometry={k:c['result'].get(k) for k in ('signal_reference','stop_price','target_price','risk_distance','barrier_price','remaining_target_space_r')},path=path))
    groups=[]
    for side,route,status in sorted({(r['side'],r['route'],r['status']) for r in rows}):
        sub=[r for r in rows if (r['side'],r['route'],r['status'])==(side,route,status)]
        groups.append(dict(side=side,route=route,status=status,denominator=len(sub),states=dict(Counter(r['path']['state'] for r in sub)),
            full_forward=sum(r['path'].get('full_forward_coverage',False) for r in sub),
            known_barrier_touches=sum(r['path'].get('barrier_first_touch_close') is not None for r in sub)))
    return dict(rows=rows,groups=groups)

def main():
    p=argparse.ArgumentParser()
    for k in ('root','inventory','contract','output','observations-output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    if a.output.exists() or a.observations_output.exists():raise ValueError('immutable_output_exists')
    raw=a.inventory.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=INVENTORY_SHA:raise ValueError('pinned_inventory')
    inv=json.loads(raw);del raw
    controls=[c for c in inv['patterns'] if c['result'].get('pattern_observed') is True]
    if len(controls)!=2286:raise ValueError('all_original2286_required')
    wanted=defaultdict(set)
    for c in controls:
        for t in range(c['close_time'],c['close_time']+25*FIVE,FIVE):wanted[c['symbol']].add(t)
    obs=defaultdict(lambda:defaultdict(list));retained=0;events=0
    def visit(e):
        nonlocal retained,events
        events+=1
        if events%250000==0:print(json.dumps(dict(events=events,retained=retained)),flush=True)
        kind=e.get('kind');receipts=[e['receipt']] if kind=='LIVE_CLOSED_RECEIPT' else e.get('receipts',[]) if kind=='REST_HISTORY_OBSERVATION' else []
        for b in receipts:
            s,t=b.get('symbol'),b.get('close_time')
            if s not in wanted or t not in wanted[s]:continue
            if b.get('market_environment')!='binance_usdm_public' or b.get('timeframe')!='5m' or b.get('closed') is not True:
                raise ValueError('foreign_receipt')
            op,hi,lo,cl=(D(str(b[k])) for k in ('open','high','low','close'))
            if not all(v.is_finite() and v>0 for v in (op,hi,lo,cl)) or lo>min(op,cl) or hi<max(op,cl):raise ValueError('invalid_ohlc')
            if b['open_time']!=t-FIVE+1 or not t<b['received_at_ms']<=e['recorded_at_ms']:raise ValueError('invalid_receipt_clock')
            cell=obs[s][t]
            value=dict(open=str(op),high=str(hi),low=str(lo),close=str(cl),open_time=b['open_time'],received_at_ms=b['received_at_ms'])
            if value in cell:continue
            if len(cell)>=8 or retained>=200000 or len(obs)>1024:raise ValueError('retention_bound')
            cell.append(value);retained+=1
    start=datetime.fromtimestamp(min(t for v in wanted.values() for t in v)/1000,timezone.utc).date().isoformat()
    print(json.dumps(dict(preflight_controls=2286,wanted_symbol_clocks=sum(map(len,wanted.values())),start=start)),flush=True)
    proof=scan(a.root/'data_lake/cpc_successor/entry_v2_coverage',start,visit,captured=inv['proof']['captured_head'],max_days=7,max_bytes=5*1024**3)
    cache=dict(observations=obs,proof=proof,inventory_sha256=INVENTORY_SHA,role='COMPACT_OHLC_RECEIPT_VARIANTS_NOT_RAW_EVENT_COPY')
    with a.observations_output.open('xb') as out:
        with gzip.GzipFile(filename='',fileobj=out,mode='wb',mtime=0) as zipped:
            with io.TextIOWrapper(zipped,encoding='utf-8') as stream:json.dump(cache,stream,separators=(',',':'),sort_keys=True)
    result=dict(schema='SuccessorOriginalNativeGeometryPathsV1',runtime_authority='NONE',economic_cure='OPEN',
        inventory_sha256=INVENTORY_SHA,contract_sha256=hashlib.sha256(a.contract.read_bytes()).hexdigest(),
        cache_sha256=hashlib.sha256(a.observations_output.read_bytes()).hexdigest(),proof=proof,retained_variants=retained,**analyze(controls,obs))
    with a.output.open('x',encoding='utf-8',newline='\n') as f:json.dump(result,f,sort_keys=True,indent=2)
    print(json.dumps(dict(terminal=True,rows=len(result['rows']),groups=result['groups'])),flush=True)

if __name__=='__main__':main()
