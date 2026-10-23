"""Public LAST bounds during six real trade windows; not Demo MARK equivalence."""
from collections import defaultdict
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,'/mnt/SlotEng/Project/trading')
import tools
tools.__path__=['/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
from tools.read_successor_certified_spans import scan
STAGE=Path('/tmp/successor_impulse_origin_20261010');ROOT=Path('/mnt/SlotEng/Project/trading')


def measure(row,owner,observations):
    side=row['side'];sign=D(1 if side=='long' else -1)
    entry_ms=int(owner['entry_order']['updateTime']);exits=owner['exit_progress']['exit_orders']
    exit_ms=max(int(e['updateTime']) for e in exits)
    if entry_ms>=exit_ms:raise ValueError('trade_clock')
    entry=D(owner['entry_order']['avgPrice']);risk=sign*(entry-D(owner['original_stop_price']))
    if risk<=0:raise ValueError('risk')
    initial=[p for p in owner['protection_history'] if p['orderType']=='STOP_MARKET' and p['clientAlgoId'].startswith('v4stop_')]
    target=[p for p in owner['protection_history'] if p['orderType']=='TAKE_PROFIT_MARKET']
    if len(initial)!=1 or len(target)!=1:raise ValueError('initial_brackets')
    sl=D(str(initial[0]['triggerPrice']));tp=D(str(target[0]['triggerPrice']))
    first=entry_ms//300000*300000;last=exit_ms//300000*300000
    bars=[];missing=[];conflicts=[]
    for start in range(first,last+300000,300000):
        vs=observations.get(start+299999,[])
        if not vs:missing.append(start+299999);continue
        values={tuple(D(str(b[k])) for k in ('open','high','low','close')) for b in vs}
        if len(values)!=1:conflicts.append(start+299999);continue
        bars.append(vs[0])
    base=dict(candidate=row['successor_candidate_id'],symbol=row['symbol'],side=side,outcome=row['outcome'],entry_ms=entry_ms,exit_ms=exit_ms,
        initial_emitted_stop=str(sl),initial_emitted_target=str(tp),missing=missing,conflicts=conflicts,
        source_basis='PUBLIC_LAST_NOT_DEMO_MARK_OR_EXECUTABLE_QUOTE',
        public_bar_variants={str(t):vs for t,vs in observations.items() if first+299999<=t<=last+299999})
    if missing or conflicts:return dict(base,state='UNKNOWN_PUBLIC_GRID')
    sl_touch=lambda b:D(str(b['low']))<=sl if sign>0 else D(str(b['high']))>=sl
    tp_touch=lambda b:D(str(b['high']))>=tp if sign>0 else D(str(b['low']))<=tp
    complete=[b for b in bars if b['open_time']>=entry_ms and b['close_time']<=exit_ms]
    points=[b for b in bars if entry_ms<=b['close_time']<=exit_ms]
    stop_points=[b['close_time'] for b in points if sign*(D(str(b['close']))-sl)<=0]
    target_points=[b['close_time'] for b in points if sign*(D(str(b['close']))-tp)>=0]
    return dict(base,state='MEASURED',overlapping_blocks=len(bars),contained_blocks=len(complete),within_trade_close_points=len(points),
        public_stop_in_contained_block=any(sl_touch(b) for b in complete),public_target_in_contained_block=any(tp_touch(b) for b in complete),
        public_stop_in_overlap_upper=any(sl_touch(b) for b in bars),public_target_in_overlap_upper=any(tp_touch(b) for b in bars),
        first_public_stop_close_point=min(stop_points) if stop_points else None,
        first_public_target_close_point=min(target_points) if target_points else None,
        within_trade_terminal_point_r=str(sign*(D(str(points[-1]['close']))-entry)/risk) if points else None,
        overlap_role='UPPER_BOUNDS_MAY_INCLUDE_BEFORE_ENTRY_AFTER_EXIT',first_touch_order_verified=False)


def main():
    source=STAGE/'successor_fresh_six_contexts_20261012_v1.json';raw=source.read_bytes()
    if hashlib.sha256(raw).hexdigest()!='88683800de9ccb69165f30273b5313c5405dad2325298d72a089900be4c5872e':raise ValueError('source_pin')
    source_data=json.loads(raw);cohort=json.loads((STAGE/'successor_fresh_six_cohort_20261012_v1.json').read_bytes())
    obs=defaultdict(lambda:defaultdict(list));bounds={}
    for r in cohort['rows']:
        o=cohort['owners'][r['successor_candidate_id']];a=o['entry_order']['updateTime'];b=max(e['updateTime'] for e in o['exit_progress']['exit_orders'])
        bounds[r['symbol']]=(int(a)//300000*300000+299999,int(b)//300000*300000+299999)
    def visit(row):
        kind=row['kind']
        if kind not in ('LIVE_CLOSED_RECEIPT','REST_HISTORY_OBSERVATION'):return
        receipts=[row['receipt']] if kind=='LIVE_CLOSED_RECEIPT' else row.get('receipts',[])
        for b in receipts:
            if b.get('symbol') not in bounds:continue
            lo,hi=bounds[b['symbol']]
            if not lo<=b['close_time']<=hi:continue
            if b.get('timeframe')!='5m' or b.get('closed') is not True or b.get('market_environment')!='binance_usdm_public':raise ValueError('foreign_receipt')
            target=obs[b['symbol']][b['close_time']]
            if any(x['source_ref']==b['source_ref'] for x in target):continue
            if len(target)>=16:raise ValueError('variant_bound')
            target.append(b)
    proof=scan(ROOT/'data_lake/cpc_successor/entry_v2_coverage',source_data['proof'],set(bounds),visit)
    rows=[]
    for r in cohort['rows']:
        try:rows.append(measure(r,cohort['owners'][r['successor_candidate_id']],obs[r['symbol']]))
        except ValueError as e:rows.append(dict(candidate=r['successor_candidate_id'],symbol=r['symbol'],state='UNKNOWN',reason=str(e)))
    result=dict(rows=rows,proof=proof,source_sha256=hashlib.sha256(raw).hexdigest(),runtime_authority='NONE',
        exchange_requests=0,financial_writes=0,economic_validation=False,demo_mark_paths_verified=False,
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    target=STAGE/'successor_fresh_public_path_20261012_v3.json'
    with target.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps(dict(rows=[{k:v for k,v in r.items() if k!='public_bar_variants'} for r in rows],proof=proof)))


if __name__=='__main__':main()
