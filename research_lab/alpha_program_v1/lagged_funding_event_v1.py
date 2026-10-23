"""Pure causal event proposals; no IO, prices, cash model or order authority."""
from collections import Counter
from decimal import Decimal
import hashlib
import json
from typing import Iterable,Mapping,Any

FIVE=300000
BASE_ROUNDTRIP=Decimal('0.001')
SCHEMA='LaggedFundingEventProposalV1'


def nominal_clock(timestamp:int)->int:
    return ((timestamp+FIVE//2)//FIVE)*FIVE


def proposals(records:Iterable[Mapping[str,Any]],*,entry_from_ms:int,entry_until_ms:int,as_of_ms:int)->dict:
    if any(type(x)is not int for x in (entry_from_ms,entry_until_ms,as_of_ms)) or not 0<entry_from_ms<entry_until_ms<=as_of_ms:
        raise ValueError('declared_readiness_clocks')
    groups={};total=0
    for raw in records:
        total+=1
        if total>300000:raise ValueError('funding_row_bound')
        symbol=raw['symbol'];time=raw['timestamp']
        if not isinstance(symbol,str) or not symbol.isalnum() or symbol!=symbol.upper() or not symbol.endswith('USDT'):
            raise ValueError('usdt_symbol_required')
        if type(time)is not int or time<=0 or isinstance(raw['funding_rate'],bool):raise ValueError('funding_clock_or_rate')
        rate=Decimal(str(raw['funding_rate']))
        if not rate.is_finite():raise ValueError('finite_funding_required')
        if time>as_of_ms:continue
        group=groups.setdefault(symbol,{})
        if time in group:raise ValueError('duplicate_observed_payment')
        group[time]=rate
    result=[];reasons=Counter()
    for symbol,group in sorted(groups.items()):
        history=sorted(group.items())
        for i in range(1,len(history)):
            previous,latest=history[i-1],history[i]
            interval=nominal_clock(latest[0])-nominal_clock(previous[0])
            if interval<=0:raise ValueError('aliased_or_nonpositive_nominal_interval')
            predicted=nominal_clock(latest[0])+interval;entry=predicted-FIVE;exit_time=predicted+FIVE
            if not entry_from_ms<=entry<entry_until_ms:reasons['outside_declared_entry_window']+=1;continue
            if entry<=latest[0]:reasons['entry_not_after_source_observation']+=1;continue
            # A new payment known BEFORE entry supersedes this old forecast.
            # A future payment AFTER entry never changes this decision.
            if i+1<len(history) and history[i+1][0]<=entry:
                reasons['forecast_superseded_before_entry']+=1;continue
            if abs(latest[1])<=BASE_ROUNDTRIP:reasons['lag_coupon_not_above_declared_base_friction']+=1;continue
            identity=dict(schema=SCHEMA,symbol=symbol,input_payments=[(previous[0],str(previous[1])),(latest[0],str(latest[1]))],
                          predicted_payment_ms=predicted,entry_ms=entry,exit_ms=exit_time)
            cid=hashlib.sha256(json.dumps(identity,sort_keys=True,separators=(',',':')).encode()).hexdigest()
            result.append(dict(candidate=cid,symbol=symbol,side='short' if latest[1]>0 else 'long',
                               forecast_input_payments=identity['input_payments'],latest_observed_payment_ms=latest[0],
                               lag_funding_rate=str(latest[1]),predicted_payment_ms=predicted,interval_ms=interval,
                               entry_ms=entry,exit_ms=exit_time,base_roundtrip_friction=str(BASE_ROUNDTRIP),
                               runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False,
                               no_current_or_future_rate_in_decision=True,receipt_publication_proof=False))
    result.sort(key=lambda r:(r['entry_ms'],-abs(Decimal(r['lag_funding_rate'])),r['symbol'],r['candidate']))
    return dict(schema=SCHEMA,proposals=result,reasons=dict(reasons),rows_read=total,observed_symbols=len(groups),
                no_price_returns_evaluated=True,runtime_authority='NONE',execution_authority='NONE',economic_validation=False)


def capacity(proposed:list[dict],max_positions:int=10)->dict:
    if type(max_positions)is not int or not 1<=max_positions<=10:raise ValueError('operator_capacity_limit')
    ordered=sorted(proposed,key=lambda r:(r['entry_ms'],-abs(Decimal(r['lag_funding_rate'])),r['symbol'],r['candidate']))
    live=[];selected=[];excluded=[]
    for row in ordered:
        if row.get('eligible_for_execution')is not False or any(row.get(k)!='NONE' for k in ('runtime_authority','execution_authority')):
            raise ValueError('research_authority_only')
        live=[r for r in live if r['exit_ms']>row['entry_ms']]
        reason='symbol_overlap' if any(r['symbol']==row['symbol'] for r in live) else 'account_capacity' if len(live)>=max_positions else None
        if reason:excluded.append(dict(candidate=row['candidate'],reason=reason));continue
        selected.append(row);live.append(row)
    return dict(selected=selected,exclusions=excluded,max_positions=max_positions,
                max_notional_usdt='100',notional_is_ceiling_not_allocation=True,
                selection_role='PROVISIONAL_CAPACITY_NOT_TRADABILITY',runtime_authority='NONE',execution_authority='NONE',
                eligible_for_execution=False,economic_validation=False)
