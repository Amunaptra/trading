"""Cold entry-time accounting; incomplete exposure never becomes zero/final PnL."""
from collections import Counter
from datetime import datetime,timezone
from decimal import Decimal as D
from tools.successor_entry_cash_identity import verify


def millis(value):
    at=datetime.fromisoformat(value.replace('Z','+00:00'))
    if at.tzinfo is None:raise ValueError('aware_clock')
    delta=at.astimezone(timezone.utc)-datetime(1970,1,1,tzinfo=timezone.utc)
    return (delta.days*86400+delta.seconds)*1000+delta.microseconds//1000


def number(value):
    if isinstance(value,bool):raise ValueError('boolean_cash')
    n=D(str(value))
    if not n.is_finite():raise ValueError('nonfinite_cash')
    return n


def closed_cash(item):
    owner=item['owner'];row=item['canonical'];plan=owner['signal_plan'];cid=item['candidate']
    if not row or row['status']!='closed':raise ValueError('canonical_close_missing')
    if any(plan[k]!=v for k,v in (('candidate_id',cid),('symbol',row['symbol']),('side',row['side']),('plan_hash',row['plan_hash']))):
        raise ValueError('closed_owner_identity')
    proof=verify(row,owner['entry_order']);qty=number(proof['quantity'])
    side=row['side']
    if side not in ('long','short'):raise ValueError('side')
    sign=1 if side=='long' else -1
    exits=owner.get('exit_orders') or ([owner['exit_order']] if owner.get('exit_order') else [])
    if not exits or len({e['orderId'] for e in exits})!=len(exits):raise ValueError('unique_exit_fills')
    if sum((number(e['executedQty']) for e in exits),D(0))!=qty:raise ValueError('closed_quantity_conservation')
    for e in exits:
        if (e['symbol']!=row['symbol'] or e['side']!=('SELL' if sign>0 else 'BUY') or e['status']!='FILLED'
            or e['reduceOnly'] not in (True,'true') or type(e.get('time'))is not int or e['time']<owner['entry_order']['time']):
            raise ValueError('closing_fill_identity')
    gross=sign*(sum((number(e['cumQuote']) for e in exits),D(0))-number(owner['entry_order']['cumQuote']))
    fee=number(row['commission_usdt']);net=number(row['net_pnl_usdt'])
    if gross!=number(row['realized_pnl_usdt']) or gross-fee!=net:raise ValueError('closed_cash_identity')
    source_stop=number(owner['original_stop_price']);entry=number(proof['cash_vwap'])
    risk=sign*(entry-source_stop)*qty
    history=owner.get('protection_history',[])+owner.get('verified_protection',[])
    triggers={e['clientAlgoId'] for e in history}
    funding=row.get('funding_reconciliation')
    return dict(gross=str(gross),fees=str(fee),net_excluding_funding=str(net),
                initial_stop_risk=str(risk) if risk>0 else None,net_original_stop_r=str(net/risk) if risk>0 else None,
                last_exit_ms=max(e['time'] for e in exits),outcome=row['outcome'],evaluation_eligible=row.get('evaluation_eligible'),
                evaluation_reason=row.get('evaluation_reason'),execution_incident=owner.get('execution_incident'),
                all_exits_match_recorded_protection=all(e['clientOrderId'] in triggers for e in exits),
                original_stop=str(source_stop),recorded_trigger_prices=[dict(client=e['clientAlgoId'],trigger=e['triggerPrice']) for e in history],
                funding=funding)


def evaluate(capture,seal,*,policy_drift=None):
    start=millis(seal['entry_window_start']);end=millis(seal['entry_window_end_exclusive']);cutoff=millis(seal['reporting_cutoff'])
    observed=capture['observed_at_ms']
    if not start<end<=cutoff:raise ValueError('fixed_window')
    ids=[r['candidate'] for r in capture['owners']]
    if len(set(ids))!=len(ids):raise ValueError('duplicate_reservation')
    phase='BEFORE_WINDOW' if observed<start else 'ACCRUING' if observed<end else 'REPORTING_LAG' if observed<cutoff else 'REPORTABLE'
    if phase=='BEFORE_WINDOW':
        return dict(phase=phase,financial_summary=None,reason='NO_PROSPECTIVE_OUTCOMES_YET',economic_cure_established=False)
    records=[];entered=[]
    for item in capture['owners']:
        owner=item['owner'];plan=owner['signal_plan'];state=item['state'];binding=owner['binding']
        source_time=plan.get('close_time');prepared=binding.get('prepared_at_ms')
        entry=owner.get('entry_order');entry_ms=entry.get('time') if entry else None
        known_entry=entry is not None and type(entry_ms)is int and number(entry.get('executedQty','0'))>0
        source_in=type(source_time)is int and start<=source_time<end
        prepared_in=type(prepared)is int and start<=prepared<end
        entry_in=known_entry and start<=entry_ms<end
        if not (source_in or prepared_in or entry_in):continue
        r=dict(candidate=item['candidate'],symbol=plan['symbol'],side=plan['side'],ledger_state=state,
               source_in_window=source_in,intent_in_window=prepared_in,entry_in_window=entry_in,
               source_ms=source_time,intent_ms=prepared,entry_ms=entry_ms,
               classification='ENTRY_OUTSIDE_WINDOW' if known_entry else 'ENTRY_NOT_PROVEN',cash=None)
        if entry_in:
            r['entry_utc_day']=datetime.fromtimestamp(entry_ms/1000,timezone.utc).date().isoformat()
            if state!='CLOSED':r['classification']='OPEN_OR_UNRESOLVED_ENTRY'
            else:
                try:
                    cash=closed_cash(item)
                    if cash['last_exit_ms']>cutoff:
                        r['classification']='CENSORED_AT_REPORTING_CUTOFF'
                        r['later_close_recorded']=True
                    else:r.update(classification='CLOSED_CASH_RECONCILED',cash=cash)
                except (ValueError,TypeError,KeyError,ArithmeticError) as error:
                    r.update(classification='CLOSED_CASH_UNKNOWN',reason=str(error))
            entered.append(r)
        elif not known_entry and state=='EXPIRED_UNSENT':
            evidence=owner.get('unsent_expiry_evidence') or {}
            if evidence.get('entry_write_attempted') is False and not entry:
                r['classification']='KNOWN_UNSENT_EXPIRY'
        records.append(r)
    reconciled=[r for r in entered if r['cash'] is not None]
    unresolved=[r for r in entered if r['cash'] is None]
    unknown_entry=[r for r in records if r['classification']=='ENTRY_NOT_PROVEN']
    owner_ids={r['candidate'] for r in capture['owners']}
    attempts=capture.get('attempts')
    attempts_complete=attempts is not None and capture.get('all_attempt_rows_read') is True
    if attempts is None:attempts=[r['attempt'] for r in capture['owners'] if r.get('attempt') is not None]
    attempt_ids=[r['candidate_id'] for r in attempts]
    if len(set(attempt_ids))!=len(attempt_ids):raise ValueError('duplicate_attempt')
    attempt_rows=[]
    for attempt in attempts:
        at=(attempt.get('preparation_trace') or {}).get('started_at_ms');finished=attempt.get('finished_at_ms')
        at_in=type(at)is int and start<=at<end
        finished_in=type(finished)is int and start<=finished<end
        if not at_in and not (at is None and finished_in):continue
        attempt_rows.append(dict(candidate=attempt['candidate_id'],status=attempt['status'],started_at_ms=at,
                                 finished_at_ms=finished,start_membership_known=type(at)is int,
                                 reservation_present=attempt['candidate_id'] in owner_ids,
                                 recorded_entry_order_id=attempt.get('entry_order_id')))
    orphan_entry_uncertainty={r['candidate'] for r in attempt_rows if not r['reservation_present'] and r['recorded_entry_order_id'] is not None}
    def subtotal(rows):
        wins=[number(r['cash']['net_excluding_funding']) for r in rows if number(r['cash']['net_excluding_funding'])>0]
        losses=[number(r['cash']['net_excluding_funding']) for r in rows if number(r['cash']['net_excluding_funding'])<0]
        risk_rows=[number(r['cash']['net_original_stop_r']) for r in rows if r['cash']['net_original_stop_r'] is not None]
        return dict(closed_count=len(rows),gross=str(sum((number(r['cash']['gross']) for r in rows),D(0))),
                    fees=str(sum((number(r['cash']['fees']) for r in rows),D(0))),
                    realized_net_subtotal_excluding_funding=str(sum((number(r['cash']['net_excluding_funding']) for r in rows),D(0))),
                    net_positive_count=len(wins),net_negative_count=len(losses),net_zero_count=len(rows)-len(wins)-len(losses),
                    mean_positive_net=str(sum(wins,D(0))/len(wins)) if wins else None,
                    mean_negative_net=str(sum(losses,D(0))/len(losses)) if losses else None,
                    net_original_stop_r_observed=len(risk_rows),mean_net_original_stop_r=str(sum(risk_rows,D(0))/len(risk_rows)) if risk_rows else None,
                    outcomes=dict(Counter(r['cash']['outcome'] for r in rows)))
    days={}
    for at in range(start,end,86400000):
        key=datetime.fromtimestamp(at/1000,timezone.utc).date().isoformat()
        group=[x for x in entered if x['entry_utc_day']==key]
        valid=[x for x in group if x['cash'] is not None]
        days[key]=dict(entry_count=len(group),unresolved_count=len(group)-len(valid),**subtotal(valid))
    by_side={s:subtotal([r for r in reconciled if r['side']==s]) for s in ('long','short')}
    funding_known=[];funding_missing=[]
    for r in reconciled:
        f=r['cash']['funding']
        if not f or type(f.get('asof_ms'))is not int or f['asof_ms']>cutoff or f.get('status')!='RECONCILED_AS_OF':
            funding_missing.append(r['candidate']);continue
        try:cash=number(f['funding_cash_flow_usdt'])
        except (ValueError,ArithmeticError,KeyError):funding_missing.append(r['candidate']);continue
        funding_known.append(dict(candidate=r['candidate'],cash=str(cash),asof_ms=f['asof_ms'],final=f.get('final_settlement')is True))
    complete=(phase=='REPORTABLE' and not unresolved and not unknown_entry and not orphan_entry_uncertainty and attempts_complete and not policy_drift
              and capture.get('all_reservation_rows_read') is True and capture['canonical_parity']['ok'] is True)
    total=subtotal(reconciled)
    return dict(phase=phase,records=records,source_decisions_with_reservation_in_window=sum(r['source_in_window'] for r in records),
                intent_records_in_window=sum(r['intent_in_window'] for r in records),actual_entry_count=len(entered),
                attempt_records=attempt_rows,attempt_start_count=sum(r['start_membership_known'] for r in attempt_rows),
                attempt_membership_unknown_count=sum(not r['start_membership_known'] for r in attempt_rows),
                attempt_ledger_complete_read=attempts_complete,orphan_attempt_entry_membership_unknown=sorted(orphan_entry_uncertainty),
                classification_counts=dict(Counter(r['classification'] for r in records)),
                realized_closed_subtotal=total,unresolved_entry_count=len(unresolved),entry_membership_unknown_count=len(unknown_entry),
                complete_ledger_entry_cohort_cash_excluding_funding=total['realized_net_subtotal_excluding_funding'] if complete else None,
                by_entry_utc_day=days,by_side=by_side,
                clean_diagnostic=subtotal([r for r in reconciled if r['cash']['evaluation_eligible'] is True]),
                excluded_or_unknown_eligibility_diagnostic=subtotal([r for r in reconciled if r['cash']['evaluation_eligible'] is not True]),
                funding_known_asof=funding_known,funding_unavailable_or_after_cutoff=funding_missing,
                funding_known_subtotal=str(sum((number(r['cash']) for r in funding_known),D(0))),
                funding_final_for_all_reconciled=bool(reconciled) and len(funding_known)==len(reconciled) and all(r['final'] for r in funding_known),
                policy_drift=policy_drift or [],source_opportunity_coverage='UNKNOWN_RESERVATION_ONLY_READER',
                all_account_exchange_exposure_verified=False,cross_database_atomic_snapshot=False,economic_cure_established=False,automatic_promotion=False,
                runtime_authority='NONE',execution_authority='NONE',financial_writes=0,exchange_requests=0)
