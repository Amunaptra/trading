import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research_lab.cpc_successor_v1 import run_entry_admission_probe_v2 as runner
from research_lab.cpc_successor_v1.tests.test_entry_admission_v2 import prepared
from research_lab.cpc_successor_v1.tests.test_entry_market_join_v2 import inputs


class AdmissionReplayTests(unittest.TestCase):
    def fixture(self):
        core,args,live=prepared()
        history=copy.deepcopy(list(core._bars['AAAUSDT'].values()))
        other=inputs('short')
        structures={'long':args['structure'],'short':other['structure']}
        barriers={'long':args['barriers'],'short':other['barriers']}
        payload=dict(schema_version='CPCSuccessorEntryMarketLiveProbeV2',
            status='SOURCE_AND_MARKET_CAPTURED',runtime_authority='NONE',execution_authority='NONE',
            eligible_for_execution=False,exchange_writes=0,symbol='AAAUSDT',
            decision_time=args['structure']['decision_time'],context_receipt_cutoff_ms=args['as_of_ms'],
            source_receipts=history+[live],live_closed_receipt=live,completed_at_ms=args['as_of_ms'],
            structures=structures,max_close_delay_ms=1000,
            policy_sha256=hashlib.sha256(json.dumps(args['policy'],sort_keys=True).encode()).hexdigest(),
            joins={'long':{'entry':{'status':'ENTRY_WINDOW_OBSERVED'}},
                   'short':{'entry':{'status':'WAIT_BREAKOUT'}}})
        return args['policy'],structures,barriers,payload

    def run_probe(self, mutate=None):
        policy,structures,barriers,payload=self.fixture()
        if mutate:mutate(payload)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/'research_lab/config/cpc_successor_entry_window_v2.json'
            path.parent.mkdir(parents=True);path.write_text(json.dumps(policy))
            with patch.object(runner,'_context',return_value=(structures,barriers)), \
                 patch('urllib.request.urlopen',side_effect=AssertionError('network_not_allowed')), \
                 patch('socket.create_connection',side_effect=AssertionError('network_not_allowed')):
                return runner.replay(root,payload)

    def test_saved_actual_receipt_replay_is_not_claimed_as_new_live_signal(self):
        report=self.run_probe()
        self.assertEqual(report['status'],'SAVED_SOURCE_REPLAY_VERIFIED')
        self.assertEqual(report['evidence_role'],'RECORDED_RECEIPT_REPLAY_NOT_NEW_LIVE_OBSERVATION')
        self.assertEqual(report['exchange_requests'],0)
        self.assertEqual(report['bootstrap_snapshot']['pending_symbols'],0)
        self.assertEqual(report['final_snapshot']['counters']['closed_bar_work_ready'],1)

    def test_source_authority_and_policy_drift_are_rejected(self):
        for key,value in (('execution_authority','V4'),('exchange_writes',1),
                          ('policy_sha256','modified'),('status','UNAVAILABLE')):
            with self.assertRaises(ValueError):self.run_probe(lambda p:p.update({key:value}))

    def test_frozen_context_drift_is_not_hidden(self):
        def change(payload):
            payload['structures']=copy.deepcopy(payload['structures'])
            payload['structures']['long']['regime']['confidence']=.9
        with self.assertRaisesRegex(ValueError,'context_drift'):self.run_probe(change)

    def test_replay_status_drift_is_not_hidden(self):
        def change(payload):payload['joins']['long']['entry']['status']='WAIT_BREAKOUT'
        with self.assertRaisesRegex(ValueError,'pattern_result_drift'):self.run_probe(change)
