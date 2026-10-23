import copy
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
import tempfile
from pathlib import Path
import sqlite3
import json
import subprocess
import sys
import unittest

from research_lab.cpc_successor_v1.signal_plan_v2 import digest, candidate_identity
from execution_layer_v4.tests.test_successor_allocation_v2 import allocation_fixture, account_fixture, LIMITS
from execution_layer_v4.src.successor_allocation_v2 import prepare_allocated_binding
from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations


def candidate(index=0, side='long'):
    args = allocation_fixture(side)
    p = args['signal_plan']; symbol = 'TEST'+str(index)+'USDT'
    p['symbol'] = symbol
    p['candidate_id'] = candidate_identity(symbol,side,p['close_time'])
    p['plan_hash'] = digest({k:v for k,v in p.items() if k != 'plan_hash'})
    for k in ('quote','rules','compatibility','bracket_facts'):args[k]['symbol']=symbol
    prepared = prepare_allocated_binding(**args)
    if prepared['status'] != 'ALLOCATION_BINDING_PREPARED':raise AssertionError(prepared)
    return dict(signal_plan=p,prepared=prepared,limits=LIMITS,
        account=account_fixture(args['now_ms']),now_ms=args['now_ms'])


def process_reserve(values):
    path,args = values
    return SuccessorReservations(path).reserve(**args)


class ReservationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/'reservations.sqlite'
        self.ledger=SuccessorReservations(self.path)

    def tearDown(self):self.temp.cleanup()

    def test_existing_schema_open_does_not_claim_writer_or_rewrite(self):
        from unittest.mock import patch
        with patch.object(SuccessorReservations,'_transaction',side_effect=AssertionError('unchanged_schema_write_forbidden')):
            existing=SuccessorReservations(self.path)
        self.assertEqual(existing.active(),[])

    def test_reserved_binding_roundtrips_verified_fill_owner_both_sides(self):
        from execution_layer_v4.src.successor_v4_intent_v2 import build_verified_fill_intent
        from decimal import Decimal
        for i,side in enumerate(('long','short')):
            args=candidate(i,side);result=self.ledger.reserve(**args)
            self.assertEqual(result['status'],'RESERVED',result)
            binding=result['reservation']['binding'];req=binding['entry_request']
            order=dict(symbol=req['symbol'],clientOrderId=req['newClientOrderId'],side=req['side'],
                type='LIMIT',timeInForce='IOC',positionSide='BOTH',status='FILLED',orderId=100+i,
                origQty=req['quantity'],executedQty=req['quantity'],avgPrice=req['price'])
            position=dict(symbol=req['symbol'],positionSide='BOTH',entryPrice=req['price'],
                positionAmt=str(Decimal(req['quantity'])*(1 if side=='long' else -1)))
            intent=build_verified_fill_intent(signal_plan=args['signal_plan'],binding=binding,
                order=order,position=position,submitted_at_ms=args['now_ms'])
            self.assertEqual(intent['status'],'VERIFIED_FILL_INTENT_READY',intent)
            self.assertEqual(intent['intent']['risk_reservation_reference'],result['reservation']['reference'])

    def test_parallel_candidates_exactly_ten_then_block(self):
        args=[candidate(i) for i in range(14)]
        with ThreadPoolExecutor(max_workers=7) as pool:
            result=list(pool.map(lambda a:SuccessorReservations(self.path).reserve(**a),args))
        self.assertEqual(sum(r['status']=='RESERVED' for r in result),10,result)
        self.assertEqual(sum(r.get('reason')=='operator_position_limit_reached' for r in result),4,result)

    def test_independent_process_writers_cannot_exceed_ten(self):
        args=[(str(self.path),candidate(i)) for i in range(13)]
        with ProcessPoolExecutor(max_workers=4) as pool:
            result=list(pool.map(process_reserve,args))
        self.assertEqual(sum(r['status']=='RESERVED' for r in result),10,result)

    def test_crash_after_attempt_commit_remains_occupied(self):
        args=candidate();self.ledger.reserve(**args);p=args['signal_plan']
        claim=dict(candidate_id=p['candidate_id'],signal_plan_hash=p['plan_hash'],now_ms=args['now_ms'])
        code='import json,os,sys; from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations; SuccessorReservations(sys.argv[1]).claim_submit(**json.loads(sys.argv[2])); os._exit(77)'
        proc=subprocess.run([sys.executable,'-c',code,str(self.path),json.dumps(claim)],check=False)
        self.assertEqual(proc.returncode,77)
        claim['now_ms']=p['expires_at_ms']+100000
        result=SuccessorReservations(self.path).claim_submit(**claim)
        self.assertEqual(result['status'],'SUBMITTING')
        self.assertFalse(result['first_attempt'])

    def test_parallel_duplicates_keep_one_slot_fixed_binding_and_reference(self):
        args=candidate()
        with ThreadPoolExecutor(max_workers=4) as pool:
            result=list(pool.map(lambda _:SuccessorReservations(self.path).reserve(**args),range(8)))
        self.assertEqual(sum(r['status']=='RESERVED' for r in result),1,result)
        self.assertEqual(len({r['reservation']['reference'] for r in result}),1)
        first = result[0]['reservation']
        self.assertEqual(first['binding']['risk_evidence']['reference'],first['reference'])
        again=SuccessorReservations(self.path).reserve(**args)
        self.assertEqual(again['reservation'],first)

    def test_existing_account_and_external_pending_count(self):
        args=candidate()
        args['account']['positions']=[dict(symbol=f'COIN{i}USDT',positionAmt='1',positionSide='BOTH') for i in range(9)]
        args['account']['entry_orders']=[dict(symbol='LASTUSDT',positionSide='BOTH',reduceOnly=False)]
        self.assertEqual(self.ledger.reserve(**args)['reason'],'operator_position_limit_reached')
        args['account']['entry_orders']=[]
        self.assertEqual(self.ledger.reserve(**args)['occupied_after'],10)

    def test_same_symbol_or_stale_incomplete_snapshot_blocks(self):
        args=candidate()
        args['account']['positions']=[dict(symbol=args['signal_plan']['symbol'],positionAmt='1',positionSide='BOTH')]
        self.assertEqual(self.ledger.reserve(**args)['reason'],'symbol_already_open_or_reserved')
        args=candidate();args['account']['complete']=False
        self.assertEqual(self.ledger.reserve(**args)['status'],'REJECTED')

    def test_account_read_latency_uses_original_window_not_quote_age_rule(self):
        args=allocation_fixture();start=args['now_ms']
        args['now_ms']+=4700
        args['quote']['observed_at_ms']=args['now_ms']
        args['compatibility']['observed_at_ms']=args['now_ms']
        prepared=prepare_allocated_binding(**args)
        self.assertEqual(prepared['status'],'ALLOCATION_BINDING_PREPARED',prepared)
        request=dict(signal_plan=args['signal_plan'],prepared=prepared,limits=LIMITS,
            account=account_fixture(start),now_ms=args['now_ms'])
        self.assertEqual(self.ledger.reserve(**request)['status'],'RESERVED')
        request['now_ms']=args['signal_plan']['expires_at_ms']
        self.assertEqual(self.ledger.reserve(**request)['status'],'REJECTED')

    def test_collateral_is_transactionally_held(self):
        args=candidate();args['account']['available_usdt']='10'
        self.assertEqual(self.ledger.reserve(**args)['status'],'RESERVED')
        args=candidate(1);args['account']['available_usdt']='10'
        self.assertEqual(self.ledger.reserve(**args)['reason'],'available_margin_already_reserved')

    def test_restart_claim_is_once_and_attempt_does_not_expire(self):
        args=candidate();r=self.ledger.reserve(**args)
        p=args['signal_plan']
        claim=dict(candidate_id=p['candidate_id'],signal_plan_hash=p['plan_hash'],now_ms=args['now_ms'])
        self.assertTrue(self.ledger.claim_submit(**claim)['first_attempt'])
        self.assertFalse(SuccessorReservations(self.path).claim_submit(**claim)['first_attempt'])
        claim['now_ms']=p['expires_at_ms']+100000
        self.assertEqual(self.ledger.claim_submit(**claim)['status'],'SUBMITTING')
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute('SELECT state FROM reservations').fetchone()[0],'SUBMITTING')

    def test_expired_unsent_does_not_renew_candidate(self):
        args=candidate();self.ledger.reserve(**args);p=args['signal_plan']
        result=self.ledger.claim_submit(candidate_id=p['candidate_id'],signal_plan_hash=p['plan_hash'],now_ms=p['expires_at_ms'])
        self.assertEqual(result['status'],'EXPIRED_UNSENT')
        self.assertFalse(result['first_attempt'])
        self.assertEqual(self.ledger.reserve(**args)['state'],'EXPIRED_UNSENT')

    def test_only_exact_terminal_zero_fill_releases(self):
        args=candidate();r=self.ledger.reserve(**args);p=args['signal_plan']
        self.ledger.claim_submit(candidate_id=p['candidate_id'],signal_plan_hash=p['plan_hash'],now_ms=args['now_ms'])
        request=r['reservation']['binding']['entry_request']
        order=dict(symbol=p['symbol'],clientOrderId=request['newClientOrderId'],status='EXPIRED',
            executedQty='0',origQty=request['quantity'],side=request['side'],type='LIMIT',timeInForce='IOC',positionSide='BOTH')
        for field,value in (('clientOrderId','wrong'),('executedQty','0.1'),('status','NEW')):
            bad=dict(order);bad[field]=value
            with self.assertRaises(ValueError):
                self.ledger.reconcile_terminal_zero_fill(candidate_id=p['candidate_id'],order=bad)
        self.assertTrue(self.ledger.reconcile_terminal_zero_fill(candidate_id=p['candidate_id'],order=order)['released'])
        self.assertEqual(self.ledger.reserve(**args)['state'],'TERMINAL_ZERO_FILL')

    def test_tampering_or_failed_preparation_never_reserves(self):
        for mutate in (lambda a:a['prepared'].update(status='REJECTED'),
                lambda a:a['prepared']['binding']['entry_request'].update(quantity='100000'),
                lambda a:a['limits'].update(max_open_positions=11)):
            args=copy.deepcopy(candidate());mutate(args)
            self.assertEqual(self.ledger.reserve(**args)['status'],'REJECTED')
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM reservations').fetchone()[0],0)


if __name__ == '__main__':unittest.main()
