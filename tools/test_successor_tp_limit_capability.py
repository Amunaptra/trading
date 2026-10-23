"""Controlled Demo capability probe; keep original SL+TP until owned test cleanup.

No natural TP policy changes. Supplemental conditional LIMIT is far from the
market, queried and cancelled before the established protected E2E closes.
An uncertain supplemental order leaves natural entries paused.
"""
from datetime import datetime,timezone
from decimal import Decimal,ROUND_DOWN
import argparse
import json
from pathlib import Path
import sys
import time


def wait_cancelled(client, algo_id, *, timeout=5.0, sleep=time.sleep, clock=time.monotonic):
    """Bounded read-only reconciliation; cancellation ACK is not terminal state."""
    deadline=clock()+timeout
    while True:
        result=client.demo_get('/fapi/v1/algoOrder',{'algoId':algo_id})
        if result.get('ok') and result['data'].get('algoStatus')=='CANCELED':return result
        if clock()>=deadline:return result
        sleep(.25)


def probe_child(client, symbol, algo_id, *, timeout=40.0):
    """Observe an activated conditional's owned child, never infer a fill."""
    deadline=time.monotonic()+timeout; snapshots=[]
    while True:
        reply=client.demo_get('/fapi/v1/algoOrder',{'algoId':algo_id})
        if not reply.get('ok'):raise ValueError('trigger_probe_algo_read_unavailable')
        row=reply['data'];actual=row.get('actualOrderId')
        snapshots.append({k:row.get(k) for k in ('algoId','algoStatus','actualOrderId','actualQty','triggerTime')})
        snapshots=snapshots[-8:]
        if actual and int(actual)>0:
            child=client.demo_get('/fapi/v1/order',{'symbol':symbol,'orderId':int(actual)})
            if not child.get('ok'):raise ValueError('trigger_probe_child_read_unavailable')
            return dict(trigger_observed=True,algo=reply,child=child,snapshots=snapshots)
        if time.monotonic()>=deadline:
            return dict(trigger_observed=False,algo=reply,snapshots=snapshots)
        time.sleep(1)


def cancel_child(client, symbol, child):
    """Exact child cancellation followed by bounded read-only terminal proof."""
    result=client.signed_delete('/fapi/v1/order',{'symbol':symbol,'orderId':child['orderId']})
    deadline=time.monotonic()+5
    while True:
        read=client.demo_get('/fapi/v1/order',{'symbol':symbol,'orderId':child['orderId']})
        if read.get('ok') and read['data'].get('status') in ('CANCELED','FILLED','EXPIRED'):
            return dict(response=result,terminal=read,verified=True)
        if time.monotonic()>=deadline:return dict(response=result,terminal=read,verified=False)
        time.sleep(.25)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--triggered-nonfill',action='store_true')
    parser.add_argument('--observation-seconds',type=int,choices=(40,90),default=40)
    options=parser.parse_args()
    from tools.successor_writer_namespace import require_manager_namespace
    require_manager_namespace()
    from tools import test_successor_br_protection_demo as probe
    from tools.repair_successor_velvet_incident import maintenance_lock
    from tools.verify_successor_full_universe import account_evidence
    from execution_layer_v4.successor_demo_consumer_v2 import Consumer,atomic
    from execution_layer_v4.successor_demo_gateway_v2 import milliseconds
    root=Path('/srv/ai-server/trading');policy_path=root/'execution_layer_v4/config/successor_demo_activation_v2.json'
    with maintenance_lock():
        original=json.loads(policy_path.read_text())
        if original.get('orders_enabled') is not True:raise ValueError('expected_active_demo_before_probe')
        if account_evidence(root)['account_positions_count']:raise ValueError('account_not_flat_no_test')
        from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
        if SuccessorReservations(root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').active():
            raise ValueError('active_reservation_no_test')
        backup=root/'backups'/('successor_tp_limit_probe_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir();atomic(backup/'activation.json',original)
        atomic(policy_path,dict(original,orders_enabled=False))
    capability={};instances=[]
    class ProbeConsumer(Consumer):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs);instances.append(self)
            from tools.successor_demo_probe_warmup import warm_quote
            warm_quote(self.gateway,'ETHUSDT')
            market=self.gateway.market
            def bootstrap_market(symbol,**options):
                # Established FULL E2E bootstrap: a fresh REST recovery is
                # allowed before drafting the plan, not an expired-plan retry.
                if options.get('deadline_ms') is None:options['deadline_ms']=milliseconds()+5000
                return market(symbol,**options)
            self.gateway.market=bootstrap_market
        def prepare_and_dispatch(self,plan,**kwargs):
            result=super().prepare_and_dispatch(plan,**kwargs)
            if result.get('status')!='PROTECTED_OPEN':return result
            # A supplemental test failure must not skip the established
            # protected test's owned close. Unknown supplemental writes still
            # keep natural entries paused after the base test closes its fill.
            try:self.supplemental(plan)
            except Exception as exc:
                capability.update(probe_error_type=type(exc).__name__,probe_error=str(exc)[:160])
                atomic(backup/'capability.json',capability)
            return result

        def supplemental(self,plan):
            row=next(r for r in self.ledger.active() if r['candidate_id']==plan['candidate_id'])
            tick=Decimal(self.gateway.symbol_ticks[plan['symbol']])
            far=(Decimal(row['entry_order']['avgPrice'])*Decimal('.5')/tick).to_integral_value(rounding=ROUND_DOWN)*tick
            trigger=far
            if options.triggered_nonfill:
                # Read-only Demo mark and current executable bid. A one-tick
                # gap failed on the real exchange when mark moved during the
                # request; retain a small explicit engineering-only buffer.
                import requests
                from execution_layer_v4.src.successor_demo_transport_v2 import DEMO
                with requests.Session() as session:
                    session.trust_env=False
                    response=session.get(DEMO+'/fapi/v1/premiumIndex',params={'symbol':plan['symbol']},timeout=(3,4))
                    response.raise_for_status();mark=response.json()
                if mark.get('symbol')!=plan['symbol']:raise ValueError('demo_mark_symbol_mismatch')
                if not 0<=milliseconds()-int(mark['time'])<=2000:raise ValueError('demo_mark_not_fresh')
                value=Decimal(mark['markPrice'])
                quote=self.gateway.market(plan['symbol'])
                reference=min(value,Decimal(quote['best_bid']))
                trigger=(reference*Decimal('.9998')/tick).to_integral_value(rounding=ROUND_DOWN)*tick-tick
                far=(value*Decimal('.98')/tick).to_integral_value(rounding=ROUND_DOWN)*tick
            client_id='v4tp2_qalim_'+str(row['entry_order']['orderId'])
            request=dict(symbol=plan['symbol'],side='BUY',positionSide='BOTH',type='TAKE_PROFIT',
                triggerPrice=str(trigger),price=str(far),timeInForce='GTC',quantity=row['entry_order']['executedQty'],
                reduceOnly='true',workingType='MARK_PRICE',clientAlgoId=client_id)
            capability.update(request=request,position_protected_by_original_market_legs=True,
                triggered_nonfill_test=options.triggered_nonfill,supplemental_write_claimed=True)
            atomic(backup/'capability.json',capability)
            capability['response']=self.gateway.client.submit_algo_order(request)
            # Always exact lookup after POST; unknown response never retries.
            lookup=self.gateway.client.demo_get('/fapi/v1/algoOrder',{'clientAlgoId':client_id})
            capability['lookup']=lookup
            if lookup.get('ok'):
                order=lookup['data']
                if (order.get('clientAlgoId')!=client_id or order.get('symbol')!=plan['symbol']
                        or order.get('side')!='BUY' or order.get('orderType')!='TAKE_PROFIT'
                        or order.get('reduceOnly') not in (True,'true')
                        or Decimal(order.get('price','0'))!=far):raise ValueError('limit_probe_identity_mismatch')
                observed=probe_child(self.gateway.client,plan['symbol'],order['algoId'],timeout=options.observation_seconds) if options.triggered_nonfill else None
                if observed:capability['trigger_observation']=observed
                if observed and observed['trigger_observed']:
                    child=observed['child']['data']
                    if (child.get('symbol')!=plan['symbol'] or child.get('side')!='BUY'
                            or child.get('type')!='LIMIT' or child.get('reduceOnly') not in (True,'true')
                            or Decimal(child['price'])!=far):raise ValueError('limit_child_identity_mismatch')
                    expected=dict(request,stopPrice=request['triggerPrice'],newClientOrderId=client_id)
                    production_check=self.gateway.limit_target_order(expected,self.gateway.position(plan['symbol']))
                    capability['production_child_verification']=production_check
                    if not production_check or not production_check.get('successor_child_verified'):
                        raise ValueError('production_exact_child_verification_failed')
                    capability['nonfill_observed']=child.get('status')=='NEW' and Decimal(child['executedQty'])==0
                    capability['child_cancel']=cancel_child(self.gateway.client,plan['symbol'],child)
                    capability['supplemental_cleanup_verified']=capability['child_cancel']['verified']
                else:
                    capability['cancel_response']=self.gateway.client.cancel_algo_order(symbol=plan['symbol'],algo_id=order['algoId'])
                    final=wait_cancelled(self.gateway.client,order['algoId'])
                    capability['after_cancel']=final
                    capability['supplemental_cleanup_verified']=final.get('ok') is True and final['data'].get('algoStatus')=='CANCELED'
                capability['conditional_limit_supported']=True
            else:
                error=capability['response'].get('error',{})
                capability['conditional_limit_supported']=False
                capability['supplemental_cleanup_verified']=isinstance(error.get('code'),int) and error['code'] not in (-1006,-1007)
            atomic(backup/'capability.json',capability)
    probe.Consumer=ProbeConsumer
    probe.REPORT=root/'research_lab/reports'/('successor_tp_limit_protected_demo_'+backup.name.rsplit('_',1)[-1]+'.json')
    sys.argv=[sys.argv[0],'--symbol','ETHUSDT']
    try:
        probe.main()
        if not capability.get('supplemental_cleanup_verified'):raise ValueError('supplemental_order_unverified_entries_stay_paused')
        with maintenance_lock():
            if json.loads(policy_path.read_text())!=dict(original,orders_enabled=False):raise ValueError('activation_drift_no_restore')
            account=account_evidence(root)
            if account['account_positions_count'] or instances[0].ledger.active():raise ValueError('not_flat_no_restore')
            atomic(policy_path,original)
            atomic(backup/'final.json',dict(capability=capability,account=account,policy_restored=True,
                natural_tp_policy_changed=False,fill_quality_tested=False))
        print(json.dumps(dict(backup=str(backup),capability=capability,policy_restored=True,natural_tp_policy_changed=False)),flush=True)
    except Exception as exc:
        restored=False
        # No supplemental POST and no active fill: restore only after fresh
        # authenticated flatness and original-policy checks. Never unpause an
        # unknown order outcome or a protection/closure incident.
        if not capability:
            with maintenance_lock():
                from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
                client=instances[0].gateway.client if instances else DemoTransport(json.loads((root/'execution_layer_v4/config/settings.json').read_text()))
                normal=client.open_orders('ETHUSDT');conditional=client.open_algo_orders('ETHUSDT')
                algos=conditional.get('data')
                if isinstance(algos,dict):algos=algos.get('orders')
                clean=(normal.get('ok') is True and normal.get('data')==[]
                    and conditional.get('ok') is True and algos==[])
                if (json.loads(policy_path.read_text())==dict(original,orders_enabled=False)
                        and account_evidence(root)['account_positions_count']==0
                        and clean
                        and not SuccessorReservations(root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').active()):
                    atomic(policy_path,original);restored=True
        atomic(backup/'incomplete.json',dict(capability=capability,policy_restored=restored,
            natural_entries_paused=not restored,error_type=type(exc).__name__,error=str(exc)))
        raise


if __name__=='__main__':main()
