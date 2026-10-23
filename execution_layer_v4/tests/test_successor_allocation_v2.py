"""Preparation only; all capital/headroom values here are test fixtures."""
import copy
import json
from pathlib import Path
import unittest
from decimal import Decimal

from execution_layer_v4.tests.test_successor_demo_binding_v2 import fixture
from execution_layer_v4.src.successor_allocation_v2 import select_demo_allocation, prepare_allocated_binding, account_facts

ROOT = Path(__file__).resolve().parents[2]
LIMITS = json.loads((ROOT/'research_lab/config/cpc_successor_operator_limits_v2.json').read_text())


def allocation_fixture(side='long'):
    args = fixture(side)[2]
    plan, now = args['signal_plan'], args['now_ms']
    brackets = dict(environment='binance_futures_demo', symbol=plan['symbol'], observed_at_ms=now,
        brackets=[dict(notionalFloor='0', notionalCap='10000', maintMarginRatio='.005', cum='0', initialLeverage=75)])
    args.pop('reservation')
    args.update(limits=LIMITS, bracket_facts=brackets, requested_notional_usdt='100',
        available_usdt='1000', cost_allowance_usdt='.2', liquidation_buffer_r='1')
    return args


def account_fixture(now, positions=None, orders=None, available='1000'):
    return dict(environment='binance_futures_demo', complete=True, position_mode='ONE_WAY',
        multi_assets_margin=False, read_started_at_ms={k:now for k in ('positions','entry_orders','balance')},
        positions=positions or [], entry_orders=orders or [], available_usdt=available)


class AllocationTests(unittest.TestCase):
    def test_read_probe_cannot_send_or_change_host(self):
        from tools.probe_successor_demo_capacity_v2 import ReadOnlyDemoClient, DEMO
        client = ReadOnlyDemoClient.__new__(ReadOnlyDemoClient)
        for method,host,path,signed in (
                ('POST',DEMO,'/fapi/v1/leverage',True),
                ('DELETE',DEMO,'/fapi/v1/order',True),
                ('GET','https://fapi.binance.com','/fapi/v2/account',True),
                ('GET',DEMO,'/fapi/v2/account',False)):
            with self.assertRaisesRegex(RuntimeError,'allowlisted'):
                client._request(method,host,path,signed=signed)

    def test_joins_binding_both_sides_geometry_and_ceilings(self):
        for side in ('long', 'short'):
            args = allocation_fixture(side); before = copy.deepcopy(args)
            out = prepare_allocated_binding(**args)
            self.assertEqual(out['status'], 'ALLOCATION_BINDING_PREPARED', out)
            self.assertEqual(args, before)
            allocation, binding = out['allocation'], out['binding']
            q, p = (Decimal(binding['entry_request'][k]) for k in ('quantity','price'))
            self.assertLessEqual(q*p, 100)
            if side == 'short':
                self.assertLessEqual(q*Decimal(args['signal_plan']['stop_price']), 100)
            self.assertEqual(binding['protection_spec']['stop_price'], args['signal_plan']['stop_price'])
            self.assertEqual(binding['protection_spec']['target_price'], args['signal_plan']['target_price'])
            self.assertGreaterEqual(allocation['leverage'],5)
            self.assertLessEqual(allocation['leverage'],20)
            self.assertFalse(out['executable'])
            self.assertFalse(out['reservation_created'])

    def pure(self, side='long', **changes):
        args = allocation_fixture(side)
        keep = {k:args[k] for k in ('signal_plan','limits','bracket_facts','requested_notional_usdt',
            'available_usdt','cost_allowance_usdt','liquidation_buffer_r','now_ms')}
        keep['entry_bound'] = args['signal_plan']['entry_reference']
        keep.update(changes)
        return keep

    def test_wider_stop_lowers_leverage_and_never_moves_geometry(self):
        from research_lab.cpc_successor_v1.signal_plan_v2 import digest
        for side in ('long','short'):
            narrow = self.pure(side)
            narrow['cost_allowance_usdt'] = '0'
            p = narrow['signal_plan']; price = Decimal(p['entry_reference'])
            p['stop_price'] = str(price*(Decimal('.99') if side=='long' else Decimal('1.01')))
            p['target_price'] = str(price*(Decimal('1.3') if side=='long' else Decimal('.7')))
            p['plan_hash'] = digest({k:v for k,v in p.items() if k!='plan_hash'})
            a = select_demo_allocation(**narrow)
            self.assertEqual(a['allocation']['leverage'],20)
            wide = copy.deepcopy(narrow)
            p = wide['signal_plan']
            p['stop_price'] = str(price*(Decimal('.95') if side=='long' else Decimal('1.05')))
            p['plan_hash'] = digest({k:v for k,v in p.items() if k!='plan_hash'})
            before = copy.deepcopy(wide)
            b = select_demo_allocation(**wide)
            self.assertEqual(b['status'],'ALLOCATION_PREPARED',b)
            self.assertLess(b['allocation']['leverage'], a['allocation']['leverage'])
            self.assertEqual(wide,before)
            self.assertEqual(Decimal(b['allocation']['max_loss_usdt']),5)

    def test_unaffordable_no_safe_leverage_or_excess_notional_reject(self):
        for changes in ({'available_usdt':'0'}, {'requested_notional_usdt':'100.01'},
                        {'liquidation_buffer_r':'1000'}, {'cost_allowance_usdt':'-1'}):
            self.assertEqual(select_demo_allocation(**self.pure(**changes))['status'],'REJECTED')

    def test_brackets_fresh_demo_and_symbol_specific(self):
        for field, value in (('environment','prod'), ('symbol','BTCUSDT'), ('observed_at_ms',1)):
            args = self.pure(); args['bracket_facts'][field] = value
            self.assertEqual(select_demo_allocation(**args)['status'],'REJECTED')
        for field,value in (('initialLeverage',True),('notionalFloor','1'),('maintMarginRatio','NaN'),('cum','1')):
            args = self.pure(); args['bracket_facts']['brackets'][0][field] = value
            self.assertEqual(select_demo_allocation(**args)['status'],'REJECTED')

    def test_bracket_cap_and_liquidation_tier_recalculation(self):
        args = self.pure('short'); args['cost_allowance_usdt'] = '0'
        args['bracket_facts']['brackets'] = [
            dict(notionalFloor=0,notionalCap=101,maintMarginRatio='.005',cum=0,initialLeverage=12),
            dict(notionalFloor=101,notionalCap=10000,maintMarginRatio='.01',cum='.505',initialLeverage=10)]
        result = select_demo_allocation(**args)
        self.assertEqual(result['status'],'ALLOCATION_PREPARED',result)
        self.assertLessEqual(result['allocation']['leverage'],12)
        q = Decimal('100')/Decimal(args['entry_bound'])
        liq = Decimal(result['allocation']['estimated_liquidation_price'])
        self.assertGreater(q*liq,101)
        margin = Decimal(result['allocation']['initial_margin_usdt'])
        equity = margin-q*(liq-Decimal(args['entry_bound']))
        maintenance = q*liq*Decimal('.01')-Decimal('.505')
        self.assertLess(abs(equity-maintenance),Decimal('1e-23'))

    def test_post_rounding_can_fail_without_increasing_size(self):
        args = allocation_fixture(); args['rules']['step_size']='10000'
        self.assertEqual(prepare_allocated_binding(**args)['status'],'REJECTED')

    def test_account_positions_pending_entries_and_protection_not_double_counted(self):
        account = account_fixture(10000,
            [dict(symbol='BTCUSDT',positionSide='BOTH',positionAmt='1')],
            [dict(symbol='ETHUSDT',positionSide='BOTH',reduceOnly=False),
             dict(symbol='BTCUSDT',positionSide='BOTH',reduceOnly=True)])
        self.assertEqual(account_facts(account,10000,not_before_ms=10000)[0], {'BTCUSDT','ETHUSDT'})
        account['read_started_at_ms']['positions'] = 1
        with self.assertRaisesRegex(ValueError,'stale'):
            account_facts(account,10000,not_before_ms=10000)
        account = account_fixture(10000); account['complete']=False
        with self.assertRaises(ValueError):account_facts(account,10000,not_before_ms=10000)


if __name__ == '__main__': unittest.main()
