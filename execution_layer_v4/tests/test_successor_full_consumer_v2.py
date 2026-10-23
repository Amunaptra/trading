"""Full-universe binding without changing order/protection policy."""
import json
from pathlib import Path
import tempfile
import unittest
import hashlib
from unittest.mock import patch

from execution_layer_v4.successor_demo_consumer_v2 import Consumer
from research_lab.cpc_successor_v1.full_universe_contract_v2 import (
    full_universe_membership,digest,FULL_OUTBOX_PLANS,FULL_OUTBOX_BYTES)
from research_lab.cpc_successor_v1.signal_outbox_v2 import SignalPlanOutbox,read_current,MAX_PLANS,MAX_BYTES
from execution_layer_v4 import successor_demo_consumer_v2 as module


class FullConsumerTests(unittest.TestCase):
    def test_real_active_cycle_consumes_sealed_full_and_legacy_outboxes_no_exchange_write(self):
        project=Path(__file__).resolve().parents[2]
        now=1000000
        symbols=['P%04dUSDT'%i for i in range(522)]
        full=full_universe_membership(dict(schema_version='SharedPublicUniverseV1',
            market_environment='binance_usdm_public',received_at_ms=now,symbols=symbols,
            raw_payload=dict(rateLimits=[dict(rateLimitType='REQUEST_WEIGHT',interval='MINUTE',intervalNum=1,limit=2400)])),now)
        cases=[('cpc_successor_coverage_membership_full_universe.json',full)]
        cases.extend((name,json.loads((project/'research_lab/config'/name).read_text())) for name in (
            'cpc_successor_coverage_membership_v2_1.json',
            'cpc_successor_coverage_membership_survivors63.json',
            'cpc_successor_coverage_membership_capacity64.json'))
        for name,manifest in cases:
            with self.subTest(symbol_count=len(manifest['symbols'])),tempfile.TemporaryDirectory() as folder:
                root=Path(folder);relative='research_lab/config/'+name;limits={};entry={}
                entry_hash=hashlib.sha256(json.dumps(entry,sort_keys=True).encode()).hexdigest()
                activation=dict(schema_version='SuccessorV4DemoActivationV2',environment='binance_futures_demo',
                    execution_authority='V4_DEMO_SUCCESSOR_V2',orders_enabled=True,mode='ACTIVE_DEMO',
                    operator_limits_sha256=module.digest(limits),membership_sha256=manifest['membership_sha256'],
                    membership_path=relative,entry_policy_sha256=entry_hash,entry_type='LIMIT_IOC',
                    stop_target_owner='ORIGINAL_SIGNAL_PLAN')
                files={relative:manifest,'execution_layer_v4/config/settings.json':{},
                    'research_lab/config/cpc_successor_operator_limits_v2.json':limits,
                    'research_lab/config/cpc_successor_entry_window_v2.json':entry,
                    'execution_layer_v4/config/successor_demo_activation_v2.json':activation}
                for path,value in files.items():
                    target=root/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_text(json.dumps(value))
                is_full=name.endswith('full_universe.json')
                bounds=dict(max_plans=FULL_OUTBOX_PLANS,max_bytes=FULL_OUTBOX_BYTES) if is_full else {}
                outbox=root/'research_lab/runtime/entry_v2_coverage/signal_plans.json'
                SignalPlanOutbox(outbox,membership_sha256=manifest['membership_sha256'],
                    entry_policy_sha256=entry_hash,clock_fn=lambda:now,**bounds).publish([])
                with patch.object(module,'DemoGateway') as gateway,patch.object(module,'milliseconds',return_value=now),\
                        patch.object(module,'read_current',wraps=read_current) as actual_reader:
                    gateway.return_value.client.read_metrics.return_value={}
                    gateway.return_value.quotes.status.return_value={}
                    consumer=Consumer(root)
                    try:consumer.cycle()
                    finally:
                        if hasattr(consumer,'initial_read_pool'):consumer.initial_read_pool.shutdown(wait=True)
                    self.assertEqual(consumer.handoff_state,'CURRENT_OUTBOX_VALIDATED')
                    status=json.loads((root/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text())
                    self.assertEqual(status['state'],'ACTIVE_DEMO')
                    self.assertTrue(status['orders_enabled'])
                    self.assertEqual(status['symbol_count'],len(manifest['symbols']))
                    self.assertEqual(status['source_handoff_state'],'CURRENT_OUTBOX_VALIDATED')
                    self.assertEqual(actual_reader.call_args.kwargs.get('max_plans',MAX_PLANS),
                        FULL_OUTBOX_PLANS if is_full else MAX_PLANS)
                    self.assertEqual(actual_reader.call_args.kwargs.get('max_bytes',MAX_BYTES),
                        FULL_OUTBOX_BYTES if is_full else MAX_BYTES)
                    for operation in ('submit_entry','configure','ensure_protection','emergency_close','preparation','account'):
                        getattr(gateway.return_value,operation).assert_not_called()

    def test_full_constructor_demo_quote_subset_and_restart_attempt_identities(self):
        symbols=['P%04dUSDT'%i for i in range(522)]
        manifest=full_universe_membership(dict(schema_version='SharedPublicUniverseV1',
            market_environment='binance_usdm_public',received_at_ms=1000,symbols=symbols,
            raw_payload=dict(rateLimits=[dict(rateLimitType='REQUEST_WEIGHT',interval='MINUTE',intervalNum=1,limit=2400)])),1000)
        manifest['demo_compatible_symbols']=symbols[:500]
        manifest['membership_sha256']=digest({k:v for k,v in manifest.items() if k!='membership_sha256'})
        relative='research_lab/config/cpc_successor_coverage_membership_full_universe.json'
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            files={relative:manifest,'execution_layer_v4/config/settings.json':{},
                'research_lab/config/cpc_successor_operator_limits_v2.json':{},
                'research_lab/config/cpc_successor_entry_window_v2.json':{},
                'execution_layer_v4/config/successor_demo_activation_v2.json':dict(
                    membership_path=relative,mode='ENTRY_DISABLED',orders_enabled=False)}
            for name,value in files.items():
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(value))
            with patch('execution_layer_v4.successor_demo_consumer_v2.DemoGateway') as gateway:
                consumer=Consumer(root)
                self.assertTrue(consumer.full_universe)
                self.assertEqual(len(consumer.symbols),522)
                self.assertEqual(consumer.attempt_identity_limit,1044)
                gateway.return_value.start_quotes.assert_called_with(set(symbols[:500]))
                for i in range(200):
                    consumer.attempts.record(dict(candidate_id=str(i),finished_at_ms=i,status='REJECTED'))
                restarted=Consumer(root)
                self.assertEqual(len(restarted.seen),200)
                gateway.return_value.submit_entry.assert_not_called()


if __name__=='__main__':unittest.main()
