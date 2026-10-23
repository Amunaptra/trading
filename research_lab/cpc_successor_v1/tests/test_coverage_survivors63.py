"""Approved exclusion only; no timing/risk change or legacy regression."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research_lab.cpc_successor_v1.coverage_resources_v2 import CoverageResources63, CoverageResources64, resource_profile
from research_lab.cpc_successor_v1.coverage_survivor63_contract import validate_survivor63, REMOVED
from research_lab.cpc_successor_v1.run_coverage_feed_v2 import validate_membership, validate_contracts, FEED, digest, CoverageWorker
from research_lab.cpc_successor_v1.tests.test_entry_market_join_v2 import inputs
from research_lab.cpc_successor_v1.tests.test_coverage_worker_v2 import fixture_rows, market, evaluate, release
from tools.prepare_successor_survivors63 import proposal

CONFIG = Path(__file__).resolve().parents[2]/'config'
PARENT = json.loads((CONFIG/'cpc_successor_coverage_membership_capacity64.json').read_text())
MEMBER = json.loads((CONFIG/'cpc_successor_coverage_membership_survivors63.json').read_text())
MARKET = json.loads((CONFIG/'cpc_successor_market_scheduler_capacity64.json').read_text())


class Survivors63Tests(unittest.IsolatedAsyncioTestCase):
    def test_exact_exclusion_and_no_new_selection(self):
        validate_survivor63(MEMBER, PARENT)
        self.assertEqual(set(PARENT['symbols'])-set(MEMBER['symbols']), {REMOVED})
        self.assertFalse(set(MEMBER['symbols'])-set(PARENT['symbols']))
        self.assertEqual(len(validate_membership(MEMBER, CoverageResources63(), at_ms=MEMBER['selected_at_ms']+1)), 63)
        for change in ({'removed_symbols': ['BTCUSDT']}, {'orders_enabled': True},
                       {'exclusion_reason': 'POOR_PERFORMANCE'}, {'selection': 'WINNERS'}):
            bad = dict(MEMBER, **change)
            bad['membership_sha256'] = digest({k:v for k,v in bad.items() if k != 'membership_sha256'})
            with self.assertRaises(ValueError):
                validate_membership(bad, CoverageResources63(), at_ms=MEMBER['selected_at_ms']+1)
        bad = deepcopy(MEMBER); bad['symbols'][0] = 'UNAPPROVEDUSDT'
        with self.assertRaises(ValueError):
            validate_survivor63(bad, PARENT)

    def test_resource_budgets_and_deadline_unchanged(self):
        policy = json.loads((CONFIG/'cpc_successor_coverage_resources_survivors63.json').read_text())
        resource = resource_profile(policy)
        self.assertEqual(resource, CoverageResources63())
        for key in CoverageResources64.__dataclass_fields__:
            if key not in ('schema_version','symbols'):
                self.assertEqual(getattr(resource,key),getattr(CoverageResources64(),key))
        for change in ({'symbols':62}, {'max_close_delay_ms':16000}, {'network_workers':5}):
            with self.assertRaises(ValueError): CoverageResources63(**change)
        validate_contracts(FEED, inputs()['policy'], MARKET, resource)

    def test_consumer63_constructor_and_quote_scope_no_order(self):
        from execution_layer_v4.successor_demo_consumer_v2 import Consumer
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            relative='research_lab/config/cpc_successor_coverage_membership_survivors63.json'
            files={relative:MEMBER, 'research_lab/config/cpc_successor_operator_limits_v2.json':{},
                'research_lab/config/cpc_successor_entry_window_v2.json':inputs()['policy'],
                'execution_layer_v4/config/settings.json':{},
                'execution_layer_v4/config/successor_demo_activation_v2.json':
                    dict(membership_path=relative,mode='ENTRY_DISABLED',orders_enabled=False)}
            for name,value in files.items():
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(value))
            with patch('execution_layer_v4.successor_demo_consumer_v2.DemoGateway') as gateway:
                consumer=Consumer(root)
                self.assertEqual(len(consumer.symbols),63)
                self.assertNotIn(REMOVED,consumer.symbols)
                gateway.return_value.start_quotes.assert_called_once_with(set(MEMBER['symbols']))
                gateway.return_value.submit_entry.assert_not_called()

    async def test_actual63_worker_evaluates_and_publishes_fixed_ttl(self):
        at=[inputs()['as_of_ms']]
        member=proposal(PARENT,at[0])
        # The original universe receipt predates fixture time; use a causal fixture.
        member['source_received_at_ms']=at[0]
        member['membership_sha256']=digest({k:v for k,v in member.items() if k!='membership_sha256'})
        with tempfile.TemporaryDirectory() as root:
            w=CoverageWorker(root,CoverageResources63(),FEED,inputs()['policy'],MARKET,member,
                clock=lambda:at[0],monotonic=lambda:1.,market_capture=lambda s:market(s,at[0]),source_budget=lambda:True)
            try:
                for symbol in member['symbols']:
                    seed,_=fixture_rows(symbol);w.core.seed(symbol,seed,as_of_ms=seed[-1]['received_at_ms']);w.seeded.add(symbol)
                w.repairs.clear(); await evaluate(w, member['symbols'])
                self.assertEqual(len(w.last_results),63)
                while w.audit_queue.rows:
                    batch=await w.audit_queue.get_batch()
                    w.writer.append_batch([json.loads(raw) for raw,_ in batch]);w.audit_queue.committed(batch)
                await w.consume_market()
                value=json.loads((w.runtime/'signal_plans.json').read_text())
                self.assertTrue(value['plans'])
                self.assertTrue(all(p['expires_at_ms']==p['close_time']+15000 for p in value['plans']))
                self.assertTrue(all(p['symbol']!=REMOVED for p in value['plans']))
            finally: release(w)
