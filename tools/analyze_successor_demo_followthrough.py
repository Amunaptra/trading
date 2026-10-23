"""Post-entry Demo trade-price close facts, never a Mark/fill backtest."""
import argparse
from collections import Counter,defaultdict
from datetime import datetime
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path

FIVE=300000


def ms(value):return int(datetime.fromisoformat(value).timestamp()*1000)


def number(value):
    if isinstance(value,bool):raise ValueError('boolean_price')
    result=D(str(value))
    if not result.is_finite() or result<=0:raise ValueError('invalid_price')
    return result


def analyze(source,capture):
    if source['missing'] or source['matched']!=len(source['rows']):raise ValueError('incomplete_sources')
    ids=[r['candidate'] for r in source['rows']]
    if len(ids)!=len(set(ids)):raise ValueError('duplicate_candidate')
    candles={};variants=Counter()
    for item in capture['symbols']:
        symbol=item['symbol']
        if symbol in candles:raise ValueError('duplicate_symbol')
        by_time={}
        for bar in item['rows']:
            if bar['symbol']!=symbol or bar['timeframe']!='5m' or bar['closed'] is not True or bar['source']!='demo_rest_poll':
                raise ValueError('demo_closed_candle_identity')
            end=bar['close_time'];opent=bar['open_time']
            if end!=opent+FIVE-1 or opent%FIVE:raise ValueError('candle_grid')
            op,hi,lo,cl=[number(bar[k]) for k in ('open','high','low','close')]
            if lo>min(op,cl) or hi<max(op,cl):raise ValueError('ohlc')
            signature=(op,hi,lo,cl)
            if end in by_time:
                if by_time[end][0]!=signature:raise ValueError('demo_price_variant_conflict')
                variants[symbol]+=1
            else:by_time[end]=(signature,bar)
        candles[symbol]=by_time
    rows=[]
    for original in source['rows']:
        cash=original['cash'];native=original['original_native_result'];symbol=cash['symbol'];side=cash['side']
        if side not in ('long','short'):raise ValueError('side')
        sign=D(1 if side=='long' else -1);start=original['signal']['close_time']
        opened,closed=ms(cash['opened_at']),ms(cash['closed_at'])
        if not start<opened<closed:raise ValueError('ownership_clock')
        level=number(native['frozen_breakout_level']);reference=number(native['signal_reference'])
        risk=number(native['risk_distance']);bars=candles.get(symbol,{})
        expected=list(range(start,((closed//FIVE)+1)*FIVE,FIVE))
        missing=[t for t in expected if t not in bars]
        initial=bars.get(start);nextbar=bars.get(start+FIVE)
        # A close timestamp inside ownership is an observed price fact even if
        # that candle opened before entry. Its high/low is NOT owned-interval MFE.
        owned=[bars[t][1] for t in sorted(bars) if opened<=t<=closed and t>start]
        first_inside_bar=next((b for b in owned if sign*(number(b['close'])-level)<=0),None)
        first_inside=first_inside_bar['close_time'] if first_inside_bar else None
        receipt_ms=int(D(str(first_inside_bar['received_at']))*1000) if first_inside_bar else None
        known_before_flat=receipt_ms is not None and first_inside<receipt_ms<closed
        # A close quote is not an executable fill; use only a price sensitivity,
        # not simulated net, and never use a candle received after actual flatness.
        sensitivity=(sign*(number(first_inside_bar['close'])-number(cash['entry_price']))*number(cash['qty'])
                     if known_before_flat else None)
        if closed<start+FIVE:phase='CLOSED_BEFORE_FIRST_NEXT_5M_CLOSE'
        elif nextbar is None:phase='FIRST_NEXT_CLOSE_MISSING'
        else:phase='FIRST_NEXT_CLOSE_BACK_INSIDE' if sign*(number(nextbar[1]['close'])-level)<=0 else 'FIRST_NEXT_CLOSE_STILL_BEYOND'
        initial_close=number(initial[1]['close']) if initial else None
        rows.append(dict(candidate=original['candidate'],symbol=symbol,side=side,outcome=cash['outcome'],
            net=str(cash['net_pnl_usdt']),source_close=start,opened_at=cash['opened_at'],closed_at=cash['closed_at'],
            ownership_duration_ms=closed-opened,first_next_close_phase=phase,
            owned_closed_price_count=len(owned),first_observed_closed_return_inside=first_inside,
            first_return_received_at_ms=receipt_ms,first_return_known_before_flat=known_before_flat,
            first_return_close_quote_gross_sensitivity=str(sensitivity) if sensitivity is not None else None,
            first_return_quote_minus_actual_gross=str(sensitivity-D(str(cash['realized_pnl_usdt']))) if sensitivity is not None else None,
            complete_expected_candle_coverage=not missing,missing_candle_closes=missing,
            demo_source_close=str(initial_close) if initial_close is not None else None,
            demo_source_close_beyond_public_reference=sign*(initial_close-level)>0 if initial_close is not None else None,
            signed_demo_minus_public_source_close_r=str(sign*(initial_close-reference)/risk) if initial_close is not None else None,
            maximum_observed_owned_close_in_source_r=str(max(sign*(number(b['close'])-number(cash['entry_price']))/risk for b in owned)) if owned else None,
            close_bar_extrema_used_as_owned_mfe=False,mark_trigger_or_exit_path_verified=False))
    groups=defaultdict(list)
    for r in rows:
        for key in ('ALL',r['outcome'],r['side'],'phase:'+r['first_next_close_phase']):groups[key].append(r)
    summary={k:dict(count=len(v),outcomes=dict(Counter(r['outcome'] for r in v)),
        net=str(sum((D(r['net']) for r in v),D(0))),complete_candle_coverage=sum(r['complete_expected_candle_coverage'] for r in v),
        any_owned_closed_return_inside=sum(r['first_observed_closed_return_inside'] is not None for r in v),
        demo_source_not_beyond_public_level=sum(r['demo_source_close_beyond_public_reference'] is False for r in v),
        return_known_before_flat=sum(r['first_return_known_before_flat'] for r in v),
        first_return_quote_minus_actual_gross=str(sum((D(r['first_return_quote_minus_actual_gross']) for r in v
            if r['first_return_quote_minus_actual_gross'] is not None),D(0)))) for k,v in sorted(groups.items())}
    return dict(rows=rows,groups=summary,identical_duplicate_rows=dict(variants),
        financial_writes=0,exchange_requests=0,runtime_authority='NONE',economic_cure=False,
        post_entry_facts_not_entry_features=True,post_hoc_rule_fitting=False,
        mark_price_path_available=False,full_tick_path_available=False,public_demo_basis_isolated=False,
        quote_gross_sensitivity_not_fill_backtest=True,alternative_net_or_funding_not_computed=True,
        source_is_public_entry_prices=True,followthrough_is_demo_trade_price=True)


def main():
    p=argparse.ArgumentParser()
    for k in ('source','capture','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();raw=a.source.read_bytes();data=a.capture.read_bytes();capture=json.loads(data)
    if hashlib.sha256(raw).hexdigest()!=capture['source_sha256']:raise ValueError('source_pin')
    out=analyze(json.loads(raw),capture)
    out['source_sha256']=hashlib.sha256(raw).hexdigest();out['capture_sha256']=hashlib.sha256(data).hexdigest()
    out['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with a.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in out.items() if k!='rows'}))


if __name__=='__main__':main()
