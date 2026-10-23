"""Bounded PUBLIC OHLC path diagnostics, not a fill/management backtest."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from tools.replay_successor_six_clock_price_owners import decode,price_signature


def path(proposal,bars,side):
    sign=D(1 if side=='long' else -1);entry=D(proposal['entry_reference'])
    risk=D(proposal['risk_distance']);stop=D(proposal['stop_price']);target=D(proposal['target_price'])
    if risk<=0:raise ValueError('positive_signal_risk_required')
    future=sorted((b for b in bars if b['close_time']>proposal['original_close_time']),key=lambda b:b['close_time'])
    result=dict(status='CENSORED_AT_RETAINED_PREFIX_END',future_bars=len(future),
        entry_is_signal_close_not_exchange_fill=True,actual_management_simulated=False,
        actual_fees_or_funding_joined=False,net_pnl='NOT_COMPUTED')
    last=proposal['original_close_time'];mfe=D(0);mae=D(0)
    for b in future:
        if b['close_time']-last!=300000:raise ValueError('future_price_path_gap')
        last=b['close_time'];high=D(str(b['high']));low=D(str(b['low']))
        favorable=high if side=='long' else low;adverse=low if side=='long' else high
        mfe=max(mfe,sign*(favorable-entry)/risk);mae=max(mae,-sign*(adverse-entry)/risk)
        hit_stop=low<=stop if side=='long' else high>=stop
        hit_target=high>=target if side=='long' else low<=target
        if hit_stop or hit_target:
            result.update(status='AMBIGUOUS_SAME_BAR_BOTH_LEVELS' if hit_stop and hit_target else
                'PUBLIC_TARGET_LEVEL_FIRST' if hit_target else 'PUBLIC_STOP_LEVEL_FIRST',first_hit_bar_close=last)
            break
    result.update(mfe_r_through_first_hit_bar=str(mfe),mae_r_through_first_hit_bar=str(mae),
        intrabar_extrema_order_unknown=True)
    return result


def analyze(source,replay):
    prices={}
    for row in source['rows']:
        _,receipts=decode(row);known=prices.setdefault(row['symbol'],{})
        for bar in receipts:
            old=known.get(bar['close_time'])
            if old and price_signature(old)!=price_signature(bar):raise ValueError('price_revision_conflict')
            known[bar['close_time']]=bar
    rows=[]
    for r in replay['rows']:
        p=r['price_owned_proposal']
        if p['status']!='PRICE_OWNED_GEOMETRY_PROPOSAL_NOT_MARKET_ADMITTED':continue
        bucket='ORIGINAL_LIQUIDITY_REJECTED' if 'quote_volume_below_floor' in r.get('native_reasons',[]) else 'NOT_REJECTED_BY_ORIGINAL_LIQUIDITY_FLOOR'
        rows.append(dict(symbol=r['symbol'],side=r['side'],close_time=r['close_time'],
            original_status=r['native_status'],original_liquidity_bucket=bucket,
            diagnostic=path(p,list(prices[r['symbol']].values()),r['side'])))
    groups={bucket:dict(Counter(r['diagnostic']['status'] for r in rows if r['original_liquidity_bucket']==bucket))
        for bucket in sorted({r['original_liquidity_bucket'] for r in rows})}
    return dict(rows=rows,proposals=len(rows),groups=groups,financial_writes=0,exchange_requests=0,
        economic_validation=False,runtime_authority='NONE',actual_execution_or_profit_lock_simulated=False,
        capacity_or_portfolio_simulated=False,forward_independent_sample=False)


def main():
    p=argparse.ArgumentParser()
    for name in ('source','replay','output'):p.add_argument('--'+name,type=Path,required=True)
    args=p.parse_args();raw=args.source.read_bytes();replay_raw=args.replay.read_bytes();r=json.loads(replay_raw)
    if hashlib.sha256(raw).hexdigest()!=r['source_sha256']:raise ValueError('source_hash')
    out=analyze(json.loads(raw),r);out['source_sha256']=hashlib.sha256(raw).hexdigest()
    out['replay_sha256']=hashlib.sha256(replay_raw).hexdigest()
    out['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with args.output.open('x',encoding='utf-8') as stream:json.dump(out,stream,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in out.items() if k!='rows'}))


if __name__=='__main__':main()
