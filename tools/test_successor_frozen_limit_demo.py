"""Protected Demo E2E for frozen LIMIT TP placement, not triggered-fill proof.

Reuses the established fresh-boundary engineering test. Natural activation,
strategy geometry and risk remain unchanged. Unknown outcomes stay paused.
"""
from datetime import datetime,timezone
import json
from pathlib import Path
import sys


def main():
    from tools.successor_writer_namespace import require_manager_namespace
    require_manager_namespace()
    from tools import test_successor_br_protection_demo as probe
    from tools.repair_successor_velvet_incident import maintenance_lock
    from tools.verify_successor_full_universe import account_evidence
    from execution_layer_v4.successor_demo_consumer_v2 import Consumer,atomic
    from execution_layer_v4.successor_demo_gateway_v2 import milliseconds
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    root=Path('/srv/ai-server/trading')
    policy=root/'execution_layer_v4/config/successor_demo_activation_v2.json'
    with maintenance_lock():
        original=json.loads(policy.read_text())
        if original.get('orders_enabled') is not True:raise ValueError('active_demo_required')
        if account_evidence(root)['account_positions_count'] or SuccessorReservations(root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').active():
            raise ValueError('fresh_flat_account_required')
        backup=root/'backups'/('successor_frozen_limit_demo_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir();atomic(backup/'activation.json',original)
        atomic(policy,dict(original,orders_enabled=False))
    instances=[];diagnostics=dict(phase='CONSTRUCT_AND_WARM_CONSUMER')
    class ProbeConsumer(Consumer):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs);instances.append(self)
            from tools.successor_demo_probe_warmup import warm_quote
            warm_quote(self.gateway,'ETHUSDT')
            request=self.gateway.client._request
            def observed_request(method,base,path,*args,**kwargs):
                response=request(method,base,path,*args,**kwargs)
                if response.get('ok') is not True:
                    error=response.get('error') or {}
                    # Endpoint/method/code only: never signed URL, query,
                    # credentials or raw request exception strings.
                    diagnostics['last_failed_request']=dict(method=method,path=path,
                        code=error.get('code') if isinstance(error,dict) else 'UNKNOWN',
                        http_status=response.get('http_status'),at_ms=milliseconds())
                    atomic(backup/'diagnostics.json',diagnostics)
                return response
            self.gateway.client._request=observed_request
            market=self.gateway.market
            def bootstrap(symbol,**options):
                if options.get('deadline_ms') is None:options['deadline_ms']=milliseconds()+5000
                return market(symbol,**options)
            self.gateway.market=bootstrap
        def prepare_and_dispatch(self,plan,**options):
            diagnostics['phase']='PREPARE_AND_DISPATCH_FRESH_PLAN'
            atomic(backup/'diagnostics.json',diagnostics)
            if not options.get('synthetic_test') or not plan.get('synthetic_test'):
                raise ValueError('engineering_cohort_required')
            options['policy']=dict(options['policy'],tp_order_type='TAKE_PROFIT')
            return super().prepare_and_dispatch(plan,**options)
    probe.Consumer=ProbeConsumer
    probe.REPORT=backup/'exchange-proof.json'
    sys.argv=[sys.argv[0],'--symbol','ETHUSDT']
    error=None
    try:
        probe.main()
        diagnostics['phase']='VERIFY_PLACEMENT_AND_OWNED_CLEANUP'
        result=json.loads(probe.REPORT.read_text())
        target=next(r for r in result['verified_protection'] if r.get('orderType')=='TAKE_PROFIT')
        if target.get('timeInForce')!='GTC' or target.get('price')!=target.get('triggerPrice'):
            from decimal import Decimal
            if target.get('timeInForce')!='GTC' or Decimal(str(target['price']))!=Decimal(str(target['triggerPrice'])):
                raise ValueError('exact_frozen_limit_price_required')
        if result['status']!='ACTUAL_DEMO_ENTRY_FILL_SL_TP_CLOSE_CLEANUP_VERIFIED':
            raise ValueError('actual_e2e_required')
    except Exception as exc:
        error=dict(type=type(exc).__name__,reason=str(exc)[:160])
    with maintenance_lock():
        account=account_evidence(root)
        flat=not account['account_positions_count'] and not SuccessorReservations(root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').active()
        from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
        client=instances[0].gateway.client if instances else DemoTransport(json.loads((root/'execution_layer_v4/config/settings.json').read_text()))
        open_orders=client.open_orders('ETHUSDT');open_algos=client.open_algo_orders('ETHUSDT')
        algos=open_algos.get('data')
        if isinstance(algos,dict):algos=algos.get('orders')
        # Flatness alone cannot authorize restoration while a test protective
        # order remains resting. Unknown read/write outcomes stay paused.
        cleanup_verified=(open_orders.get('ok') is True and open_orders.get('data')==[]
            and open_algos.get('ok') is True and algos==[])
        unchanged=json.loads(policy.read_text())==dict(original,orders_enabled=False)
        if flat and unchanged and cleanup_verified:atomic(policy,original)
        final=dict(passed=error is None and cleanup_verified,policy_restored=flat and unchanged and cleanup_verified,
            account=account,diagnostics=diagnostics,owned_test_symbol_orders_empty=cleanup_verified,
            error=error,natural_tp_policy_changed=False,triggered_fill_proven=False,
            partial_fill_proven=False,economic_validation=False)
        atomic(backup/'final.json',final)
        print(json.dumps(dict(backup=str(backup),**final)),flush=True)
    if error or not final['policy_restored']:raise ValueError('frozen_limit_demo_incomplete')


if __name__=='__main__':main()
