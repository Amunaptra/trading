"""Bounded read-only attribution of actual closed PL children to writer events."""
from collections import Counter
from contextlib import closing
from decimal import Decimal as D
import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path
import sqlite3

ROOT=Path('/srv/ai-server/trading')

def main():
    settings=json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text())
    cfg=settings.get('profit_lock_mirror') or {}
    config={k:cfg.get(k) for k in ('usdt_profit_lock','staged_r_profit_lock','apply_stop_update')}
    outputs=[]
    path=ROOT/'execution_layer_v4/runtime/profit_lock_events.jsonl'
    with path.open('rb') as stream:raw=stream.read(4*1024**2+1)
    if len(raw)>4*1024**2:raise ValueError('bounded_event_input_exceeded')
    events={}
    for line in raw.splitlines():
        event=json.loads(line)
        if event.get('ok') is True and event.get('applied') is True and event.get('clientAlgoId'):
            events.setdefault(event['clientAlgoId'],[]).append(event)
    ledger=ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
    for name in ('successor_payoff_geometry_20261010_v1.json','successor_payoff_geometry_holdout_20261010_v1.json'):
        report=json.loads((ROOT/'research_lab/reports'/name).read_text());rows=[]
        with closing(sqlite3.connect(ledger.as_uri()+'?mode=ro',uri=True)) as db:
            for row in report['rows']:
                if row['outcome']!='profit_lock':continue
                state,payload=db.execute('SELECT state,payload FROM reservations WHERE candidate=?',(row['candidate'],)).fetchone()
                if state!='CLOSED':raise ValueError('closed_state_changed')
                owner=json.loads(payload)
                if owner['signal_plan']['symbol']!=row['symbol']:raise ValueError('owner_symbol_mismatch')
                matches=[]
                for exit_order in owner['exit_orders']:
                    cid=exit_order['clientOrderId']
                    for event in events.get(cid,[]):
                        verified=(event.get('verification') or {}).get('order') or {}
                        if event['symbol']!=row['symbol'] or verified.get('clientAlgoId')!=cid:raise ValueError('event_identity_mismatch')
                        history=[r for r in owner['protection_history'] if r.get('clientAlgoId')==cid]
                        if not any(r['algoId']==verified.get('algoId') and D(r['triggerPrice'])==D(verified['triggerPrice']) for r in history):raise ValueError('event_algo_mismatch')
                        matches.append(dict(reason=event.get('reason'),created_at=event.get('created_at'),cid=cid))
                risk=D(row['initial_risk_usdt'])
                rows.append(dict(candidate=row['candidate'],symbol=row['symbol'],side=row['side'],risk=str(risk),
                    locked_usdt=str(D(row['pl_trigger_r'])*risk) if row.get('pl_trigger_r') else None,
                    locked_r=row.get('pl_trigger_r'),net_r=row['net_exit_r'],events=matches,
                    confirmed_firstbreak=bool(row.get('chosen_boundary_confirmed') and row.get('route')=='CLOSED_5M_BREAKOUT')))
        output=dict(cohort=name,rows=rows,event_reasons=dict(Counter(e['reason'] for r in rows for e in r['events'])),
            matched=sum(bool(r['events']) for r in rows),unmatched=sum(not r['events'] for r in rows),
            event_log_bound_bytes=len(raw),financial_writes=0,exchange_requests=0)
        outputs.append(output)
    result=dict(cohorts=outputs,current_nonhistorical_pl_config=config,
        event_sha256=hashlib.sha256(raw).hexdigest(),
        source_sha256=hashlib.sha256((ROOT/'execution_layer_v4/profit_lock_mirror_once.py').read_bytes()).hexdigest(),
        historical_config_reauthenticated=False,financial_writes=0,exchange_requests=0,
        scope='EXACT_OWNED_EXIT_CID_AND_ALGO_ID_TO_VERIFIED_WRITER_EVENT')
    artifact=ROOT/'research_lab/reports'/('successor_pl_attribution_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    if artifact.exists():raise ValueError('new_output_required')
    artifact.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(dict(report=str(artifact),source_sha256=result['source_sha256'],
        cohorts=[dict(cohort=c['cohort'],matched=c['matched'],unmatched=c['unmatched'],reasons=c['event_reasons']) for c in outputs],
        current_nonhistorical_pl_config=config)))

if __name__=='__main__':main()
