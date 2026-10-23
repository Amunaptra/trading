"""Inert same-session causal adapter; no execution plan or financial IO."""
from decimal import Decimal
from datetime import datetime,timezone
import hashlib
import json

HOUR=3600000
SOURCE_COMMIT='5693993e108f2b3668bd21b1dd36ae31f79d8fcd'
RULES={'BTCUSDT':(8,'reversal','reversal'),'ETHUSDT':(5,'reversal','long')}


def propose(*,symbol,entry_ms,as_of_ms,closed_hourly_bars):
    output=dict(schema_version='LaggedSameSessionProposalV1',symbol=symbol,entry_ms=entry_ms,
                runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False,
                economic_validation=False,source_commit=SOURCE_COMMIT,not_an_execution_plan=True)
    try:
        if symbol not in RULES or type(entry_ms)is not int or type(as_of_ms)is not int or not 0<entry_ms<=as_of_ms:
            raise ValueError('declared_symbol_or_clock')
        start,day_rule,night_rule=RULES[symbol]
        if entry_ms%HOUR:raise ValueError('session_hour_boundary')
        hour=datetime.fromtimestamp(entry_ms/1000,timezone.utc).hour
        if hour not in (start,(start+12)%24):raise ValueError('not_frozen_session_boundary')
        session='day' if hour==start else 'night';rule=day_rule if session=='day' else night_rule
        output.update(session=session,rule=rule,exit_ms=entry_ms+12*HOUR)
        if len(closed_hourly_bars)>48:raise ValueError('bounded_source_rows')
        needed=list(range(entry_ms-24*HOUR-1,entry_ms-12*HOUR,HOUR))
        evidence={}
        for row in closed_hourly_bars:
            if type(row.get('close_time'))is not int:raise ValueError('source_close_clock')
            end=row['close_time']
            if end>as_of_ms or end not in needed:continue
            if (row.get('symbol')!=symbol or row.get('closed')is not True
                or row.get('open_time')!=end-HOUR+1 or end%HOUR!=HOUR-1):raise ValueError('closed_source_identity')
            if isinstance(row.get('close'),bool):raise ValueError('finite_positive_close')
            value=Decimal(str(row['close']))
            if not value.is_finite() or value<=0:raise ValueError('finite_positive_close')
            if end in evidence:raise ValueError('duplicate_closed_source')
            evidence[end]=str(value)
        if rule=='long':
            # A constant long rule does not manufacture missing lag evidence.
            side='long';known_return=None;clocks=[]
        else:
            if sorted(evidence)!=needed:raise ValueError('same_session_history_missing')
            first,last=Decimal(evidence[needed[0]]),Decimal(evidence[needed[-1]])
            known_return=last/first-1
            side='short' if known_return>0 else 'long' if known_return<0 else 'flat'
            clocks=needed
        identity=dict(symbol=symbol,entry_ms=entry_ms,exit_ms=output['exit_ms'],session=session,
                      rule=rule,source_commit=SOURCE_COMMIT)
        output.update(status='PROPOSAL_ONLY' if side!='flat' else 'FLAT_PREVIOUS_SESSION',side=side,
                      known_same_session_return=str(known_return) if known_return is not None else None,
                      known_price_evidence={str(t):evidence[t] for t in clocks},
                      latest_input_close_ms=max(clocks) if clocks else None,
                      original_price_receipt_timing_verified=False,
                      proposal_id=hashlib.sha256(json.dumps(identity,sort_keys=True,separators=(',',':')).encode()).hexdigest())
        return output
    except (ValueError,TypeError,KeyError,ArithmeticError) as error:
        return dict(output,status='UNAVAILABLE',reason=str(error))
