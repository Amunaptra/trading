"""Exact synthetic SKR recovery only; no entry, blind retry or policy enable."""
from decimal import Decimal
import json
from pathlib import Path
from execution_layer_v4.successor_demo_consumer_v2 import Consumer, atomic
from execution_layer_v4.successor_demo_gateway_v2 import data
from execution_layer_v4.src.successor_exit_execution_v2 import exit_progress
from execution_layer_v4.src.successor_v4_intent_v2 import same_exchange_entry_price
from tools.repair_successor_velvet_incident import maintenance_lock

ROOT=Path('/srv/ai-server/trading')
KEY='fc9324a166368b838849256409cab195c65a38abc11c2ac75348a8d7dd0a4704'
ENTRY=401029403
REPORT=ROOT/'research_lab/reports/successor_skr_capacity_incident_recovery_20261008.json'


def main():
    with maintenance_lock():
        c=Consumer(ROOT);g=c.gateway
        if c.activation()['orders_enabled'] is not False:raise ValueError('entries_must_remain_paused')
        rows=[r for r in c.ledger.active() if r['candidate_id']==KEY]
        if len(rows)!=1:raise ValueError('exact_active_owner_required')
        row=rows[0]
        if (row['state']!='FILLED' or row['symbol']!='SKRUSDT'
                or row['signal_plan'].get('synthetic_test') is not True):
            raise ValueError('exact_synthetic_fill_required')
        lookup=g.lookup(row['binding']['entry_request'])
        if lookup['status']!='FOUND':raise ValueError('exact_entry_lookup_required')
        entry=lookup['order']
        if entry!=row['entry_order'] or entry['orderId']!=ENTRY or entry['executedQty']!='6074':
            raise ValueError('exact_entry_identity_changed')
        if g.lookup(dict(symbol='SKRUSDT',newClientOrderId='sv2exit_'+str(ENTRY)))['status']!='NOT_FOUND':
            raise ValueError('original_emergency_exit_must_be_absent')
        info=data(g.client.demo_get('/fapi/v1/exchangeInfo',signed=False))
        rules=next(r for r in info['symbols'] if r['symbol']=='SKRUSDT')
        market=next(f for f in rules['filters'] if f['filterType']=='MARKET_LOT_SIZE')
        if any(Decimal(market[k])!=v for k,v in dict(minQty=Decimal(1),maxQty=Decimal(5000),stepSize=Decimal(1)).items()):
            raise ValueError('exact_market_rules_changed')
        journal=json.loads(REPORT.read_text()) if REPORT.exists() else dict(
            candidate_id=KEY,entry_order=entry,owner_before=row,chunks={},orders_enabled=False,
            entry_resubmitted=False,emergency_claim_reset=False)
        if journal['candidate_id']!=KEY or journal['entry_order']!=entry:raise ValueError('journal_identity_changed')
        exits=[]
        for index,quantity in enumerate(('5000','1074')):
            client_id='sv2fix_'+str(ENTRY)+'_'+str(index)
            position=g.position('SKRUSDT')
            progress=exit_progress(entry=entry,position=position,exits=exits,
                owned_order_ids=[r['orderId'] for r in exits],submitted_at_ms=row['submitted_at_ms'])
            if Decimal(progress['remaining_quantity'])!=sum((Decimal(q) for q in ('5000','1074')[index:]),Decimal(0)):
                raise ValueError('remaining_owner_quantity_changed')
            if not same_exchange_entry_price(position['entryPrice'],entry['avgPrice'],entry_order=entry):
                raise ValueError('entry_price_owner_changed')
            if data(g.client.open_orders('SKRUSDT')) or data(g.client.open_algo_orders('SKRUSDT')):
                raise ValueError('concurrent_symbol_orders_no_write')
            request=dict(symbol='SKRUSDT',side='SELL',type='MARKET',positionSide='BOTH',
                reduceOnly='true',quantity=quantity,newClientOrderId=client_id,newOrderRespType='RESULT')
            found=g.lookup(request)
            if found['status']=='NOT_FOUND' and client_id not in journal['chunks']:
                # Durable per-chunk single-attempt claim BEFORE transport.
                journal['chunks'][client_id]=dict(request=request,attempted=True)
                atomic(REPORT,journal)
                g.client.submit_order(request)
                found=g.lookup(request)
            if found['status']!='FOUND':raise ValueError('chunk_unknown_no_retry')
            order=found['order']
            if (order['clientOrderId']!=client_id or order['status']!='FILLED'
                    or Decimal(order['executedQty'])!=Decimal(quantity)):
                raise ValueError('exact_chunk_fill_required_no_retry')
            exits.append(order);journal['chunks'][client_id]['verified_order']=order
            atomic(REPORT,journal)
        flat=g.position('SKRUSDT')
        if data(g.client.open_orders('SKRUSDT')) or data(g.client.open_algo_orders('SKRUSDT')):
            raise ValueError('flat_order_cleanup_not_verified')
        evidence=dict(orders=exits,owned_order_ids=[r['orderId'] for r in exits],cleanup_verified=True)
        terminal=c.ledger.save_closure(candidate_id=KEY,position=flat,exit_evidence=evidence)
        journal.update(status='EXACT_OWNED_CHUNKED_EXIT_FLAT_VERIFIED',closure=terminal,
            position_after=flat,orders_enabled=False)
        atomic(REPORT,journal)
        print(json.dumps(dict(report=str(REPORT),status=journal['status'],orders_enabled=False)))


if __name__=='__main__':main()
