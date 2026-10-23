"""Actual Consumer -> allocation -> SQLite -> dispatcher, no exchange/network."""
from concurrent.futures import Future
import copy
from pathlib import Path
import tempfile
from threading import Barrier
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock,patch

from execution_layer_v4 import successor_demo_consumer_v2 as module
from execution_layer_v4.src.successor_attempts_v2 import Attempts
from execution_layer_v4.src.successor_dispatch_v2 import DemoDispatcher
from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
from execution_layer_v4.tests.test_successor_reservations_v2 import candidate
from execution_layer_v4.tests.test_successor_dispatch_v2 import FakeGateway
from execution_layer_v4.tests.test_successor_allocation_v2 import account_fixture,allocation_fixture,LIMITS
from execution_layer_v4.tests.test_successor_consumer_batch_v2 import granted_lock


class ConsumerParallelTests(TestCase):
    def case(self,count,*,protection_barrier=False,occupied=0):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);root=Path(temp.name)
        args=[candidate(i,'long' if i%2==0 else 'short') for i in range(count)]
        for a in args:
            facts=allocation_fixture(a['signal_plan']['side'])
            for key in ('quote','rules','bracket_facts'):
                facts[key]['symbol']=a['signal_plan']['symbol'];a[key]=facts[key]
        plans=[a['signal_plan'] for a in args];now=args[0]['now_ms']
        source={a['signal_plan']['symbol']:a for a in args}
        owner=module.Consumer.__new__(module.Consumer);owner.root=root;owner.runtime=root
        owner.full_universe=True;owner.parallel_batch=True;owner.limits=LIMITS
        owner.membership=plans[0]['membership_sha256'];owner.entry_policy=plans[0]['entry_policy_sha256']
        owner.symbols=set(source);owner.seen=set();owner.last_trace={};owner.recent_attempts=[]
        owner.last_recovery=10**20;owner.published_ms=10**20;owner.outbox_seen=True
        owner.handoff_state='CURRENT_OUTBOX_VALIDATED'
        owner.source_policy={'max_cost_r':'1','min_net_target_r':'0.1'}
        policy=dict(args[0]['prepared']['binding']['margin_request'])
        policy.update(mode='ACTIVE_DEMO',orders_enabled=True,selected_notional_usdt='100',
            per_trade_risk_ceiling_usdt='2.0',
            round_trip_slippage_allowance_bp='1',max_quote_age_ms=2000,max_entry_adverse_band_bp='3',
            max_demo_spread_bp='20',max_public_demo_basis_r='.25',liquidation_buffer_r='1')
        current=[policy];owner.activation=lambda:current[0]
        account=account_fixture(now,positions=[dict(symbol='OPEN%dUSDT'%i,positionSide='BOTH',positionAmt='1') for i in range(occupied)])
        jobs={}
        for a in args:
            future=Future();future.set_result((dict(taker_rate='.0005',commission_at_ms=now,
                brackets=a['bracket_facts'],rules=a['rules']),account));jobs[a['signal_plan']['candidate_id']]=future
        owner.start_initial_reads=Mock(return_value=jobs)
        barrier=Barrier(count) if protection_barrier else None;by_symbol={}
        def market(symbol,**kwargs):
            return dict(source[symbol]['quote'],observed_at_ms=now,quote_transport='FIXTURE_'+symbol)
        def lookup(request):
            symbol=request['symbol']
            if symbol not in by_symbol:
                gateway=FakeGateway({'entry_request':request},'long' if request['side']=='BUY' else 'short')
                gateway.order['orderId']=100+list(source).index(symbol);by_symbol[symbol]=gateway
            return by_symbol[symbol].lookup(request)
        def protect(intent,position):
            if barrier is not None:barrier.wait(timeout=5)
            return by_symbol[intent['symbol']].ensure_protection(intent,position)
        gateway=SimpleNamespace(market=market,account=Mock(return_value=account),configure=Mock(),
            lookup=lookup,submit_entry=lambda request:by_symbol[request['symbol']].submit_entry(request),
            position=lambda symbol:by_symbol[symbol].position(symbol),ensure_protection=protect)
        owner.gateway=gateway;owner.ledger=SuccessorReservations(root/'ledger.sqlite3')
        owner.dispatcher=DemoDispatcher(owner.ledger,gateway,root/'order_intents.jsonl',lambda:now)
        owner.attempts=Attempts(root/'attempts.sqlite3')
        return owner,plans,now,jobs,by_symbol,current

    def cycle(self,owner,plans,now):
        with patch.object(module,'milliseconds',return_value=now),patch.object(module,'validate_activation'), \
                patch.object(module,'read_current',return_value=plans),patch.object(module,'write_lock',granted_lock):
            owner.cycle()

    def test_actual_cycle_ten_long_short_fills_and_protections_overlap(self):
        owner,plans,now,jobs,gateways,current=self.case(10,protection_barrier=True)
        before=copy.deepcopy(plans);self.cycle(owner,plans,now)
        attempts=owner.attempts.recent(10)
        self.assertEqual([r['status'] for r in attempts],['PROTECTED_OPEN']*10)
        self.assertEqual(sum(g.sends for g in gateways.values()),10)
        self.assertEqual(len(owner.ledger.active()),10);self.assertEqual(plans,before)
        self.assertFalse(owner.last_batch['admission_stopped']);self.assertEqual(owner.last_batch['completed'],10)
        self.assertEqual(owner.last_trace,{})
        for row in attempts:
            self.assertEqual(row['preparation_trace']['quote']['transport'],'FIXTURE_'+row['symbol'])
        self.assertEqual(owner.gateway.account.call_count,10)  # final checks not shared/removed

    def test_real_capacity_with_nine_external_positions_admits_only_one(self):
        owner,plans,now,jobs,gateways,current=self.case(3,occupied=9)
        self.cycle(owner,plans,now)
        self.assertEqual(sum(g.sends for g in gateways.values()),1)
        self.assertEqual(len(owner.ledger.active()),1)
        self.assertEqual(sum(r['status']=='PROTECTED_OPEN' for r in owner.attempts.recent()),1)

    def test_controlled_batch_requires_paused_natural_activation_before_seen(self):
        owner,plans,now,jobs,gateways,current=self.case(2)
        policy=dict(current[0],mode='CONTROLLED_DEMO_TEST')
        with self.assertRaisesRegex(ValueError,'paused_controlled_batch_authority_required'):
            owner.dispatch_ready_batch(plans,policy,jobs,synthetic_test=True)
        self.assertEqual(owner.seen,set());self.assertEqual(owner.ledger.active(),[])
        self.assertEqual(gateways,{})

    def test_paused_controlled_batch_preserves_explicit_synthetic_capability(self):
        owner,plans,now,jobs,gateways,current=self.case(2,protection_barrier=True)
        from research_lab.cpc_successor_v1.signal_plan_v2 import digest
        for plan in plans:
            plan['synthetic_test']=True
            plan.pop('plan_hash');plan['plan_hash']=digest(plan)
        policy=dict(current[0],mode='CONTROLLED_DEMO_TEST')
        current[0]=dict(current[0],orders_enabled=False)
        with patch.object(module,'milliseconds',return_value=now),patch.object(module,'validate_activation'):
            owner.dispatch_ready_batch(plans,policy,jobs,synthetic_test=True)
        self.assertEqual(sum(g.sends for g in gateways.values()),2)
        self.assertEqual([r['status'] for r in owner.attempts.recent()],['PROTECTED_OPEN']*2)
        self.assertFalse(owner.activation()['orders_enabled'])

    def test_read_failure_keeps_healthy_sibling_on_actual_prepare_and_dispatch(self):
        owner,plans,now,jobs,gateways,current=self.case(2)
        bad=Future();bad.set_exception(ValueError('demo_read_or_write_failed:ReadTimeout'))
        jobs[plans[0]['candidate_id']]=bad
        self.cycle(owner,plans,now)
        self.assertEqual({r['status'] for r in owner.attempts.recent()}, {'INITIAL_READ_UNAVAILABLE','PROTECTED_OPEN'})
        self.assertEqual(sum(g.sends for g in gateways.values()),1)

    def test_operator_pause_after_configure_never_reserves_or_sends(self):
        owner,plans,now,jobs,gateways,current=self.case(2)
        owner.gateway.configure.side_effect=lambda *args,**kwargs:current.__setitem__(0,dict(current[0],orders_enabled=False))
        self.cycle(owner,plans,now)
        self.assertEqual(owner.ledger.active(),[]);self.assertEqual(gateways,{})
        self.assertEqual({r['status'] for r in owner.attempts.recent()},{'OPERATOR_POLICY_CHANGED_NO_SUBMIT'})

    def test_distinct_symbol_selection_leaves_unselected_identity_unattempted(self):
        owner,plans,now,jobs,gateways,current=self.case(2)
        duplicate=dict(plans[0],candidate_id='alternate-identity')
        self.cycle(owner,[plans[0],duplicate,plans[1]],now)
        self.assertNotIn('alternate-identity',owner.seen)
        self.assertEqual(owner.last_batch['candidates'],2)
        self.assertEqual(sum(g.sends for g in gateways.values()),2)
